from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models import Avg, Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.http import require_POST

from .airports import airport_search_term
from .alerts import send_alerts
from .forms import ElderlyRequestForm, ListingFilterForm, PackageRequestForm, ServiceForm, TicketForm, TravelOfferForm
from .models import ElderlyRequest, PackageRequest, Report, RouteAlert, ServiceListing, TicketListing, TravelOffer
from .routes import accompaniment_fits_search, trip_fits_search

LISTINGS_PER_PAGE = 20


def _querystring_without(request, *keys):
    """Current search parameters minus the given ones, ready for a link."""
    params = request.GET.copy()
    for key in keys:
        params.pop(key, None)
    return params.urlencode()


def _tell_how_many_were_alerted(request, listing):
    told = send_alerts(request, listing)
    if told:
        messages.info(request, ngettext(
            "%(count)d personne sur ce trajet a été prévenue par e-mail.",
            "%(count)d personnes sur ce trajet ont été prévenues par e-mail.",
            told,
        ) % {"count": told})


def _alert_context(request, form, want):
    """The 'Alert me' box shown once a departure and an arrival are searched."""
    if not form.is_valid():
        return {}
    origin = form.cleaned_data["origin"].strip()
    destination = form.cleaned_data["destination"].strip()
    if not (origin and destination):
        return {}
    return {
        "alert_route": {"origin": origin, "destination": destination, "want": want},
        "has_alert": RouteAlert.objects.filter(
            user=request.user, depart__iexact=origin, destination__iexact=destination, want=want
        ).exists(),
    }


def _with_owner_rating(queryset):
    return queryset.select_related("user").annotate(
        average_rating=Avg("user__received_ratings__score"),
        rating_count=Count("user__received_ratings", distinct=True),
    )


@login_required
def travel(request):
    form = TravelOfferForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        offer = form.save(commit=False)
        offer.user = request.user
        offer.save()
        messages.success(request, _("Votre offre de voyage a été publiée."))
        _tell_how_many_were_alerted(request, offer)
        return redirect("demandes")
    return render(request, "posts/travel.html", {"form": form})


@login_required
def offres(request):
    offers = _with_owner_rating(TravelOffer.objects).filter(
        date__gte=timezone.localdate()
    )

    form = ListingFilterForm(request.GET)
    offers = offers.order_by("date", "-created_at")

    if form.is_valid():
        cd = form.cleaned_data

        if cd["date"]:
            offers = offers.filter(date=cd["date"])

        if cd["price"] == "free":
            offers = offers.filter(price_mode=TravelOffer.PRICE_FREE)
        elif cd["price"] == "paid":
            offers = offers.exclude(price_mode=TravelOffer.PRICE_FREE)

        # Layovers: a trip matches on its whole route, or on any of its legs
        # when the traveller offers to accompany someone (see posts/routes.py).
        if cd["origin"] or cd["destination"]:
            offers = [
                offer for offer in offers
                if trip_fits_search(offer, cd["origin"], cd["destination"])
            ]

    page = Paginator(offers, LISTINGS_PER_PAGE).get_page(request.GET.get("page"))

    return render(request, "posts/offres.html", {
        "offers": page,
        "form": form,
        "querystring": _querystring_without(request, "page"),
        **_alert_context(request, form, RouteAlert.WANT_TRIPS),
    })


@login_required
def send(request):
    form = PackageRequestForm()
    elderly_form = ElderlyRequestForm()

    if request.method == "POST":

        request_type = request.POST.get("request_type")

        # Package request
        if request_type == "package":

            form = PackageRequestForm(request.POST)

            if form.is_valid():
                package = form.save(commit=False)
                package.user = request.user
                package.save()

                messages.success(request, _("Votre demande d'envoi a été publiée."))
                _tell_how_many_were_alerted(request, package)

                return redirect("offres")

        # Elderly assistance request
        elif request_type == "elderly":

            elderly_form = ElderlyRequestForm(request.POST)

            if elderly_form.is_valid():
                elderly_request = elderly_form.save(commit=False)
                elderly_request.user = request.user
                elderly_request.save()

                messages.success(
                    request,
                    _("Votre demande d'accompagnement a été publiée.")
                )
                _tell_how_many_were_alerted(request, elderly_request)

                return redirect("demandes")

    return render(request, "posts/send.html", {
        "form": form,
        "elderly_form": elderly_form,
    })


@login_required
def demandes(request):
    today = timezone.localdate()

    demandes = _with_owner_rating(PackageRequest.objects).filter(
        date__gte=today
    )

    form = ListingFilterForm(request.GET)

    if form.is_valid():
        cd = form.cleaned_data

        if cd["origin"]:
            demandes = demandes.filter(
                depart__icontains=airport_search_term(cd["origin"])
            )

        if cd["destination"]:
            demandes = demandes.filter(
                destination__icontains=airport_search_term(cd["destination"])
            )

        if cd["date"]:
            demandes = demandes.filter(date=cd["date"])

        if cd["price"] == "free":
            demandes = demandes.filter(willing_to_pay=False)
        elif cd["price"] == "paid":
            demandes = demandes.filter(willing_to_pay=True)

    page = Paginator(
        demandes.order_by("date", "-created_at"), LISTINGS_PER_PAGE
    ).get_page(request.GET.get("page"))

    # Elderly assistance requests have their own pages ("epage") so that
    # browsing one list does not reset the other.
    elderly_requests = _with_owner_rating(ElderlyRequest.objects).filter(
        flight_date__gte=today
    ).order_by("flight_date", "heure")

    if form.is_valid():
        cd = form.cleaned_data
        if cd["date"]:
            elderly_requests = elderly_requests.filter(flight_date=cd["date"])
        # Any shared leg counts, unless the family needs the whole journey covered.
        if cd["origin"] or cd["destination"]:
            elderly_requests = [
                req for req in elderly_requests
                if accompaniment_fits_search(req, cd["origin"], cd["destination"])
            ]

    elderly_page = Paginator(
        elderly_requests, LISTINGS_PER_PAGE
    ).get_page(request.GET.get("epage"))

    return render(request, "posts/demandes.html", {
        "demandes": page,
        "elderly_requests": elderly_page,
        "form": form,
        "querystring": _querystring_without(request, "page"),
        "elderly_querystring": _querystring_without(request, "epage"),
        **_alert_context(request, form, RouteAlert.WANT_REQUESTS),
    })


@login_required
def edit_offer(request, offer_id):
    offer = get_object_or_404(
        TravelOffer,
        id=offer_id,
        user=request.user
    )

    form = TravelOfferForm(request.POST or None, instance=offer)

    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Votre offre a été modifiée."))
        return redirect("my_listings")

    return render(request, "posts/edit_offer.html", {
        "offer": offer,
        "form": form
    })


@login_required
def my_listings(request):

    package_requests = PackageRequest.objects.filter(user=request.user).order_by("-date")
    travel_offers = TravelOffer.objects.filter(user=request.user).order_by("-date")
    elderly_requests = ElderlyRequest.objects.filter(user=request.user).order_by("-flight_date")
    my_services = ServiceListing.objects.filter(user=request.user).order_by("-date")
    my_tickets = TicketListing.objects.filter(user=request.user).order_by("-date")

    return render(request, "posts/my_listings.html", {
        "package_requests": package_requests,
        "travel_offers": travel_offers,
        "elderly_requests": elderly_requests,
        "my_services": my_services,
        "my_tickets": my_tickets,
        "today": timezone.localdate(),
    })


@login_required
def edit_request(request, request_id):
    package = get_object_or_404(
        PackageRequest,
        id=request_id,
        user=request.user
    )

    form = PackageRequestForm(request.POST or None, instance=package)

    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Votre demande a été modifiée."))
        return redirect("my_listings")

    return render(request, "posts/edit_request.html", {
        "package": package,
        "form": form
    })


@login_required
def delete_offer(request, offer_id):
    offer = get_object_or_404(
        TravelOffer,
        id=offer_id,
        user=request.user
    )

    if request.method == "POST":
        offer.delete()
        messages.success(request, _("Votre offre a été supprimée."))

    return redirect("my_listings")


@login_required
def delete_request(request, request_id):
    package = get_object_or_404(
        PackageRequest,
        id=request_id,
        user=request.user
    )

    if request.method == "POST":
        package.delete()
        messages.success(request, _("Votre demande a été supprimée."))

    return redirect("my_listings")


@login_required
def edit_elderly_request(request, request_id):
    elderly_request = get_object_or_404(
        ElderlyRequest,
        id=request_id,
        user=request.user
    )

    form = ElderlyRequestForm(
        request.POST if request.method == "POST" else None,
        instance=elderly_request
    )

    if request.method == "POST" and form.is_valid():
        form.save()

        messages.success(
            request,
            _("Votre demande d'accompagnement a été modifiée.")
        )

        return redirect("my_listings")

    return render(request, "posts/edit_elderly_request.html", {
        "form": form,
        "elderly_request": elderly_request
    })


@login_required
def delete_elderly_request(request, request_id):
    elderly_request = get_object_or_404(
        ElderlyRequest,
        id=request_id,
        user=request.user
    )

    if request.method == "POST":
        elderly_request.delete()

        messages.success(
            request,
            _("Votre demande d'accompagnement a été supprimée.")
        )

    return redirect("my_listings")


# Everything that differs between the three kinds of reportable listing.
REPORTABLE = {
    "offer": {"model": TravelOffer, "field": "travel_offer", "listing_page": "offres"},
    "request": {"model": PackageRequest, "field": "package_request", "listing_page": "demandes"},
    "elderly": {"model": ElderlyRequest, "field": "elderly_request", "listing_page": "demandes"},
    "service": {"model": ServiceListing, "field": "service_listing", "listing_page": "services"},
    "ticket": {"model": TicketListing, "field": "ticket_listing", "listing_page": "tickets"},
}


def _announcement_title(post_type, announcement):
    if post_type == "offer":
        return f"{announcement.airport} → {announcement.airport2}"
    if post_type == "request":
        return announcement.description
    if post_type == "service":
        return announcement.title
    if post_type == "ticket":
        return f"{announcement.airport} → {announcement.airport2}"
    return _("Accompagnement depuis %(airport)s") % {"airport": announcement.airport}


@login_required
def report_post(request, post_type, post_id):

    config = REPORTABLE.get(post_type)
    if config is None:
        raise Http404(_("Type d'annonce introuvable."))

    announcement = get_object_or_404(config["model"], id=post_id)
    listing_page = config["listing_page"]

    context = {
        "announcement_title": _announcement_title(post_type, announcement),
        "listing_page": listing_page,
        "reasons": Report.REASON_CHOICES,
    }

    # Prevent users from reporting their own announcements
    if announcement.user == request.user:
        messages.error(request, _("Vous ne pouvez pas signaler votre propre annonce."))
        return redirect(listing_page)

    already_reported = Report.objects.filter(
        reporter=request.user,
        **{config["field"]: announcement}
    ).exists()

    if already_reported:
        messages.info(request, _("Vous avez déjà signalé cette annonce."))
        return redirect(listing_page)

    if request.method == "POST":

        reason = request.POST.get("reason")
        description = request.POST.get("description", "").strip()

        # Keep what the person typed if the form has to be shown again.
        context["selected_reason"] = reason
        context["description"] = description

        if reason not in dict(Report.REASON_CHOICES):
            messages.error(request, _("Veuillez sélectionner un motif."))

        elif len(description) > 1000:
            messages.error(request, _("Votre description ne peut pas dépasser 1000 caractères."))

        else:
            try:
                Report.objects.create(
                    reporter=request.user,
                    reason=reason,
                    description=description,
                    **{config["field"]: announcement}
                )
            except IntegrityError:
                # The same report submitted twice at the same moment.
                messages.info(request, _("Vous avez déjà signalé cette annonce."))
                return redirect(listing_page)

            messages.success(request, _("Votre signalement a bien été envoyé. Merci de votre vigilance."))
            return redirect(listing_page)

    return render(request, "posts/report_post.html", context)


@login_required
def announcement_detail(request, post_type, post_id):
    today = timezone.localdate()

    if post_type == "travel":
        announcement = get_object_or_404(
            TravelOffer.objects.select_related("user"),
            pk=post_id,
            date__gte=today,
            user__is_active=True,
        )
        announcement_label = _("Offre de voyage")

    elif post_type == "package":
        announcement = get_object_or_404(
            PackageRequest.objects.select_related("user"),
            pk=post_id,
            date__gte=today,
            user__is_active=True,
        )
        announcement_label = _("Demande de colis")

    elif post_type == "elderly":
        announcement = get_object_or_404(
            ElderlyRequest.objects.select_related("user"),
            pk=post_id,
            flight_date__gte=today,
            user__is_active=True,
        )
        announcement_label = _("Demande d'accompagnement")

    elif post_type == "service":
        announcement = get_object_or_404(
            ServiceListing.objects.select_related("user"),
            pk=post_id,
            date__gte=today,
            user__is_active=True,
        )
        announcement_label = _("Service")

    elif post_type == "ticket":
        announcement = get_object_or_404(
            TicketListing.objects.select_related("user"),
            pk=post_id,
            date__gte=today,
            user__is_active=True,
        )
        announcement_label = _("Billet d'avion")

    else:
        raise Http404(_("Type d'annonce introuvable."))

    return render(request, "posts/announcement_detail.html", {
        "announcement": announcement,
        "announcement_type": post_type,
        "announcement_label": announcement_label,
    })


@login_required
@require_POST
def create_alert(request):
    origin = request.POST.get("origin", "").strip()[:100]
    destination = request.POST.get("destination", "").strip()[:100]
    want = request.POST.get("want")
    back = {RouteAlert.WANT_TRIPS: "offres", RouteAlert.WANT_REQUESTS: "demandes"}.get(want)

    if back is None:
        raise Http404(_("Type d'alerte introuvable."))

    query = request.POST.get("query", "")
    back_url = reverse(back) + (f"?{query}" if query else "")

    if not origin or not destination:
        messages.error(request, _("Indiquez une ville de départ et une ville d'arrivée pour créer une alerte."))
        return redirect(back_url)

    existing = RouteAlert.objects.filter(
        user=request.user, depart__iexact=origin, destination__iexact=destination, want=want
    ).exists()
    if existing:
        messages.info(request, _("Vous avez déjà une alerte pour ce trajet."))
        return redirect(back_url)

    if request.user.route_alerts.count() >= RouteAlert.MAX_PER_USER:
        messages.error(request, _(
            "Vous avez déjà %(max)d alertes. Supprimez-en une dans Mon compte pour en créer une autre."
        ) % {"max": RouteAlert.MAX_PER_USER})
        return redirect(back_url)

    RouteAlert.objects.get_or_create(user=request.user, depart=origin, destination=destination, want=want)
    messages.success(request, _(
        "Alerte créée : nous vous écrirons dès qu'une annonce %(origin)s → %(destination)s sera publiée."
    ) % {"origin": origin, "destination": destination})
    return redirect(back_url)


@login_required
@require_POST
def delete_alert(request, alert_id):
    alert = get_object_or_404(RouteAlert, pk=alert_id, user=request.user)
    alert.delete()
    messages.success(request, _("Alerte %(origin)s → %(destination)s supprimée.") % {
        "origin": alert.depart, "destination": alert.destination,
    })
    return redirect(reverse("account") + "#alertes")


# Services --------------------------------------------------------------------

@login_required
def services(request):
    """Other services: shopping, documents (France), airport, welcome, carpooling, other."""
    listings = _with_owner_rating(ServiceListing.objects).filter(date__gte=timezone.localdate())

    kind = request.GET.get("kind", "")
    if kind in dict(ServiceListing.KIND_CHOICES):
        listings = listings.filter(kind=kind)
    category = request.GET.get("category", "")
    if category in dict(ServiceListing.CATEGORY_CHOICES):
        listings = listings.filter(category=category)

    form = ListingFilterForm(request.GET)
    if form.is_valid():
        cd = form.cleaned_data
        if cd["origin"]:
            listings = listings.filter(depart__icontains=airport_search_term(cd["origin"]))
        if cd["destination"]:
            listings = listings.filter(destination__icontains=airport_search_term(cd["destination"]))
        if cd["date"]:
            listings = listings.filter(date=cd["date"])
        if cd["price"] == "free":
            listings = listings.filter(paid=False)
        elif cd["price"] == "paid":
            listings = listings.filter(paid=True)

    page = Paginator(listings.order_by("date", "-created_at"), LISTINGS_PER_PAGE).get_page(request.GET.get("page"))
    return render(request, "posts/services.html", {
        "services": page,
        "form": form,
        "kind": kind,
        "category": category,
        "kinds": ServiceListing.KIND_CHOICES,
        "categories": [(value, label, ServiceListing.CATEGORY_ICONS[value])
                       for value, label in ServiceListing.CATEGORY_CHOICES],
        "querystring": _querystring_without(request, "page"),
        "kind_querystring": _querystring_without(request, "page", "kind"),
        "category_querystring": _querystring_without(request, "page", "category"),
    })


@login_required
def service_new(request):
    initial = {}
    if request.GET.get("kind") in dict(ServiceListing.KIND_CHOICES):
        initial["kind"] = request.GET["kind"]
    if request.GET.get("category") in dict(ServiceListing.CATEGORY_CHOICES):
        initial["category"] = request.GET["category"]
    form = ServiceForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        service = form.save(commit=False)
        service.user = request.user
        service.save()
        messages.success(request, _("Votre service a été publié."))
        return redirect("services")
    return render(request, "posts/service_form.html", {"form": form, "editing": False})


@login_required
def service_edit(request, service_id):
    service = get_object_or_404(ServiceListing, id=service_id, user=request.user)
    form = ServiceForm(request.POST or None, instance=service)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Votre service a été modifié."))
        return redirect("my_listings")
    return render(request, "posts/service_form.html", {"form": form, "editing": True, "service": service})


@login_required
@require_POST
def service_delete(request, service_id):
    service = get_object_or_404(ServiceListing, id=service_id, user=request.user)
    service.delete()
    messages.success(request, _("Votre service a été supprimé."))
    return redirect("my_listings")


# Plane tickets -----------------------------------------------------------------

@login_required
def tickets(request):
    """Plane tickets passed on between members, or looked for."""
    listings = _with_owner_rating(TicketListing.objects).filter(date__gte=timezone.localdate())
    kind = request.GET.get("kind", "")
    if kind in dict(TicketListing.KIND_CHOICES):
        listings = listings.filter(kind=kind)

    form = ListingFilterForm(request.GET)
    if form.is_valid():
        cd = form.cleaned_data
        if cd["origin"]:
            listings = listings.filter(airport__icontains=airport_search_term(cd["origin"]))
        if cd["destination"]:
            listings = listings.filter(airport2__icontains=airport_search_term(cd["destination"]))
        if cd["date"]:
            listings = listings.filter(date=cd["date"])

    page = Paginator(listings.order_by("date", "-created_at"), LISTINGS_PER_PAGE).get_page(request.GET.get("page"))
    return render(request, "posts/tickets.html", {
        "tickets": page,
        "form": form,
        "kind": kind,
        "querystring": _querystring_without(request, "page"),
        "kind_querystring": _querystring_without(request, "page", "kind"),
    })


@login_required
def ticket_new(request):
    initial = {}
    if request.GET.get("kind") in dict(TicketListing.KIND_CHOICES):
        initial["kind"] = request.GET["kind"]
    form = TicketForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        ticket = form.save(commit=False)
        ticket.user = request.user
        ticket.save()
        messages.success(request, _("Votre annonce de billet a été publiée."))
        return redirect("tickets")
    return render(request, "posts/ticket_form.html", {"form": form, "editing": False})


@login_required
def ticket_edit(request, ticket_id):
    ticket = get_object_or_404(TicketListing, id=ticket_id, user=request.user)
    form = TicketForm(request.POST or None, instance=ticket)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Votre annonce de billet a été modifiée."))
        return redirect("my_listings")
    return render(request, "posts/ticket_form.html", {"form": form, "editing": True, "ticket": ticket})


@login_required
@require_POST
def ticket_delete(request, ticket_id):
    ticket = get_object_or_404(TicketListing, id=ticket_id, user=request.user)
    ticket.delete()
    messages.success(request, _("Votre annonce de billet a été supprimée."))
    return redirect("my_listings")
