"""Route alerts: tell people when a new listing matches their route.

- A new trip    -> owners of package requests on that route whose deadline is on
                   or after the trip, plus everyone with a saved "trips" alert.
- A new request -> travellers with an upcoming trip on that route leaving before
                   the deadline, plus everyone with a saved "requests" alert.

One e-mail per person per new listing, never to the poster, only to members who
kept alerts on (Mon compte), at most MAX_RECIPIENTS per listing. Each e-mail is
written in the recipient's language. A sending failure never blocks publishing.
"""

import logging
import re
import unicodedata

from django.conf import settings
from django.core.mail import EmailMessage, get_connection
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from accounts.models import public_name

from .airports import airport_search_term

logger = logging.getLogger("lebonetranger")

MAX_RECIPIENTS = 50
NOT_CITY_WORDS = {
    "aeroport", "airport", "de", "du", "d", "la", "le", "les",
    "international", "intl", "gare", "ville",
}


def _plain(text):
    text = unicodedata.normalize("NFD", text or "")
    return "".join(ch for ch in text if unicodedata.category(ch) != "Mn").lower()


def city_key(text):
    """'Paris – Orly (ORY)' -> 'paris', 'Aéroport de Beyrouth' -> 'beyrouth'.

    Airports from the picker are reduced to their city first, so every Paris
    airport matches "Paris". Rough for free text, but good enough for routes.
    """
    text = airport_search_term(text)
    for word in re.split(r"[\s\-'’,()/.–]+", _plain(text)):
        if len(word) > 1 and word not in NOT_CITY_WORDS:
            return word
    return ""


def same_route(a_from, a_to, b_from, b_to):
    keys = (city_key(a_from), city_key(a_to), city_key(b_from), city_key(b_to))
    return all(keys) and keys[0] == keys[2] and keys[1] == keys[3]


def _wants_alerts(user):
    account = getattr(user, "account", None)
    wants = account.notify_alerts if account is not None else True
    return wants and user.is_active and bool(user.email)


def _language(user):
    account = getattr(user, "account", None)
    return getattr(account, "language", None) or settings.LANGUAGE_CODE


def recipients_for_trip(trip):
    from .models import PackageRequest, RouteAlert

    if not city_key(trip.airport) or not city_key(trip.airport2):
        return {}

    found = {}
    deadline = max(timezone.localdate(), trip.date)

    for req in (PackageRequest.objects.filter(date__gte=deadline)
                .exclude(user=trip.user).select_related("user", "user__account")):
        if same_route(trip.airport, trip.airport2, req.depart, req.destination):
            found.setdefault(req.user_id, {"user": req.user, "why": ("request", req.depart, req.destination)})

    for alert in (RouteAlert.objects.filter(want=RouteAlert.WANT_TRIPS)
                  .exclude(user=trip.user).select_related("user", "user__account")):
        if same_route(trip.airport, trip.airport2, alert.depart, alert.destination):
            found.setdefault(alert.user_id, {"user": alert.user, "alert": alert,
                                             "why": ("alert", alert.depart, alert.destination)})
    return found


def recipients_for_request(req):
    from .models import RouteAlert, TravelOffer

    if not city_key(req.depart) or not city_key(req.destination):
        return {}

    found = {}
    for trip in (TravelOffer.objects.filter(date__gte=timezone.localdate(), date__lte=req.date)
                 .exclude(user=req.user).select_related("user", "user__account")):
        if same_route(trip.airport, trip.airport2, req.depart, req.destination):
            found.setdefault(trip.user_id, {"user": trip.user, "why": ("trip", trip.airport, trip.airport2)})

    for alert in (RouteAlert.objects.filter(want=RouteAlert.WANT_REQUESTS)
                  .exclude(user=req.user).select_related("user", "user__account")):
        if same_route(req.depart, req.destination, alert.depart, alert.destination):
            found.setdefault(alert.user_id, {"user": alert.user, "alert": alert,
                                             "why": ("alert", alert.depart, alert.destination)})
    return found


def _why_text(why):
    kind, origin, destination = why
    if kind == "request":
        return _("votre demande d'envoi %(origin)s → %(destination)s") % {"origin": origin, "destination": destination}
    if kind == "trip":
        return _("votre trajet %(origin)s → %(destination)s") % {"origin": origin, "destination": destination}
    return _("votre alerte %(origin)s → %(destination)s") % {"origin": origin, "destination": destination}


def _email_for(target, listing, is_trip, link, settings_link):
    user = target["user"]
    poster = public_name(listing.user)
    with translation.override(_language(user)):
        if is_trip:
            subject = _("Un voyageur fait votre trajet : %(origin)s → %(destination)s le %(date)s") % {
                "origin": listing.airport, "destination": listing.airport2, "date": listing.date.strftime("%d/%m"),
            }
            summary = _("%(name)s part de %(origin)s à %(destination)s le %(date)s "
                        "et a %(weight)s kg de place dans ses bagages.") % {
                "name": poster, "origin": listing.airport, "destination": listing.airport2,
                "date": listing.date.strftime("%d/%m"), "weight": f"{listing.poids:g}",
            }
            if listing.elder:
                summary += " " + _("Cette personne peut aussi accompagner un proche.")
        else:
            subject = _("Quelqu'un a besoin de votre trajet : %(origin)s → %(destination)s") % {
                "origin": listing.depart, "destination": listing.destination,
            }
            summary = _("%(name)s cherche quelqu'un qui va de %(origin)s à %(destination)s "
                        "avant le %(date)s pour un colis (%(item)s).") % {
                "name": poster, "origin": listing.depart, "destination": listing.destination,
                "date": listing.date.strftime("%d/%m"), "item": listing.description,
            }
        body = render_to_string("posts/alert_email.txt", {
            "name": user.first_name or user.username,
            "summary": summary,
            "why": _why_text(target["why"]),
            "link": link,
            "settings_link": settings_link,
        })
    return EmailMessage(subject, body, settings.DEFAULT_FROM_EMAIL, [user.email])


def send_alerts(request, listing):
    """Send the alerts for a newly published trip or request. Returns how many people were told."""
    from .models import RouteAlert, TravelOffer

    is_trip = isinstance(listing, TravelOffer)
    found = recipients_for_trip(listing) if is_trip else recipients_for_request(listing)
    targets = [t for t in found.values() if _wants_alerts(t["user"])][:MAX_RECIPIENTS]
    if not targets:
        return 0

    kind = "travel" if is_trip else "package"
    link = request.build_absolute_uri(reverse("announcement_detail", args=[kind, listing.pk]))
    settings_link = request.build_absolute_uri(reverse("account") + "#alertes")
    emails = [_email_for(t, listing, is_trip, link, settings_link) for t in targets]

    try:
        sent = get_connection().send_messages(emails) or 0
    except Exception:
        logger.exception("Could not send route alerts for %s %s", type(listing).__name__, listing.pk)
        return 0

    alert_ids = [t["alert"].pk for t in targets if "alert" in t]
    if alert_ids:
        RouteAlert.objects.filter(pk__in=alert_ids).update(last_sent_at=timezone.now())
    return sent
