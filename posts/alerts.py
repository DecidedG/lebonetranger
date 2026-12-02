"""Route alerts: tell people when a new listing matches their route.

- A new trip    -> owners of package requests on that route whose deadline is on
                   or after the trip, plus everyone with a saved "trips" alert.
                   If the traveller offers accompaniment, also the families whose
                   request shares a leg with the trip, flying within a day of it.
- A new request -> travellers with an upcoming trip on that route leaving before
                   the deadline, plus everyone with a saved "requests" alert.
- A new accompaniment request -> travellers offering accompaniment whose trip
                   shares a leg (or a flight number) with it, within a day.

Parcels only match on the real departure and arrival (layovers are airside);
accompaniment matches on any shared leg, see posts/routes.py.

One e-mail per person per new listing, never to the poster, only to members who
kept alerts on (Mon compte), at most MAX_RECIPIENTS per listing. Each e-mail is
written in the recipient's language. A sending failure never blocks publishing.
"""

import datetime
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


def legs(points):
    """[Montréal, Paris, Beyrouth] -> {("montreal", "paris"), ("paris", "beyrouth")}."""
    keys = [city_key(p) for p in points]
    if not all(keys):
        return set()
    return {(keys[i], keys[i + 1]) for i in range(len(keys) - 1)}


def _flight_set(listing):
    return {"".join(n.split()).upper() for n in listing.flight_numbers}


def accompaniment_match(trip, req):
    """Could this traveller help with this accompaniment request?"""
    if abs((trip.date - req.flight_date).days) > 1:
        return False
    if _flight_set(trip) & _flight_set(req):
        return True  # same flight number within a day: same plane
    trip_legs, req_legs = legs(trip.route_points), legs(req.route_points)
    if not req_legs:
        return False
    if req.partial_ok:
        return bool(trip_legs & req_legs)
    return req_legs <= trip_legs


def _route_label(listing):
    return " → ".join(listing.route_points)


def _wants_alerts(user):
    account = getattr(user, "account", None)
    wants = account.notify_alerts if account is not None else True
    return wants and user.is_active and bool(user.email)


def _language(user):
    account = getattr(user, "account", None)
    return getattr(account, "language", None) or settings.LANGUAGE_CODE


def recipients_for_trip(trip):
    from .models import ElderlyRequest, PackageRequest, RouteAlert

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

    if trip.elder:
        window = (trip.date - datetime.timedelta(days=1), trip.date + datetime.timedelta(days=1))
        for req in (ElderlyRequest.objects.filter(flight_date__range=window, flight_date__gte=timezone.localdate())
                    .exclude(user=trip.user).select_related("user", "user__account")):
            if accompaniment_match(trip, req):
                found.setdefault(req.user_id, {"user": req.user, "why": ("elderly", _route_label(req), "")})
    return found


def recipients_for_elderly(req):
    from .models import TravelOffer

    found = {}
    window = (req.flight_date - datetime.timedelta(days=1), req.flight_date + datetime.timedelta(days=1))
    for trip in (TravelOffer.objects.filter(elder=True, date__range=window, date__gte=timezone.localdate())
                 .exclude(user=req.user).select_related("user", "user__account")):
        if accompaniment_match(trip, req):
            found.setdefault(trip.user_id, {"user": trip.user, "why": ("trip", _route_label(trip), "")})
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
    if not destination:  # a whole route label, layovers included
        if kind == "elderly":
            return _("votre demande d'accompagnement %(route)s") % {"route": origin}
        return _("votre trajet %(route)s") % {"route": origin}
    if kind == "request":
        return _("votre demande d'envoi %(origin)s → %(destination)s") % {"origin": origin, "destination": destination}
    if kind == "trip":
        return _("votre trajet %(origin)s → %(destination)s") % {"origin": origin, "destination": destination}
    return _("votre alerte %(origin)s → %(destination)s") % {"origin": origin, "destination": destination}


def _email_for(target, listing, kind, link, settings_link):
    user = target["user"]
    poster = public_name(listing.user)
    with translation.override(_language(user)):
        if kind == "elderly":
            subject = _("Un proche cherche un accompagnateur : %(route)s le %(date)s") % {
                "route": _route_label(listing), "date": listing.flight_date.strftime("%d/%m"),
            }
            summary = _("%(name)s cherche quelqu'un sur le vol %(flight)s du %(date)s "
                        "(%(route)s) pour accompagner un proche.") % {
                "name": poster, "flight": listing.flights_display,
                "date": listing.flight_date.strftime("%d/%m"), "route": _route_label(listing),
            }
            if listing.stop_count and listing.partial_ok:
                summary += " " + _("Une aide sur une partie du trajet convient aussi.")
        elif kind == "travel":
            subject = _("Un voyageur fait votre trajet : %(origin)s → %(destination)s le %(date)s") % {
                "origin": listing.airport, "destination": listing.airport2, "date": listing.date.strftime("%d/%m"),
            }
            summary = _("%(name)s part de %(origin)s à %(destination)s le %(date)s "
                        "et a %(weight)s kg de place dans ses bagages.") % {
                "name": poster, "origin": listing.airport, "destination": listing.airport2,
                "date": listing.date.strftime("%d/%m"), "weight": f"{listing.poids:g}",
            }
            if listing.stop_count:
                summary += " " + _("Trajet complet : %(route)s.") % {"route": _route_label(listing)}
            summary += " " + _("Prix : %(price)s.") % {"price": listing.price_label}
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
            if listing.willing_to_pay:
                summary += " " + listing.budget_label + "."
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
    from .models import ElderlyRequest, RouteAlert, TravelOffer

    if isinstance(listing, TravelOffer):
        kind, found = "travel", recipients_for_trip(listing)
    elif isinstance(listing, ElderlyRequest):
        kind, found = "elderly", recipients_for_elderly(listing)
    else:
        kind, found = "package", recipients_for_request(listing)
    targets = [t for t in found.values() if _wants_alerts(t["user"])][:MAX_RECIPIENTS]
    if not targets:
        return 0

    link = request.build_absolute_uri(reverse("announcement_detail", args=[kind, listing.pk]))
    settings_link = request.build_absolute_uri(reverse("account") + "#alertes")
    emails = [_email_for(t, listing, kind, link, settings_link) for t in targets]

    try:
        sent = get_connection().send_messages(emails) or 0
    except Exception:
        logger.exception("Could not send route alerts for %s %s", type(listing).__name__, listing.pk)
        return 0

    alert_ids = [t["alert"].pk for t in targets if "alert" in t]
    if alert_ids:
        RouteAlert.objects.filter(pk__in=alert_ids).update(last_sent_at=timezone.now())
    return sent
