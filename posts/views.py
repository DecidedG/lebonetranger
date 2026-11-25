from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models import Avg, Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .airports import airport_search_term
from .forms import ElderlyRequestForm, ListingFilterForm, PackageRequestForm, TravelOfferForm
from .models import ElderlyRequest, PackageRequest, Report, TravelOffer

LISTINGS_PER_PAGE = 20


def _querystring_without(request, *keys):
    """Current search parameters minus the given ones, ready for a link."""
    params = request.GET.copy()
    for key in keys:
        params.pop(key, None)
    return params.urlencode()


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
        messages.success(request, "Votre offre de voyage a été publiée.")
        return redirect("demandes")
    return render(request, "posts/travel.html", {"form": form})


@login_required
def offres(request):
    offers = _with_owner_rating(TravelOffer.objects).filter(
        date__gte=timezone.localdate()
    )

    form = ListingFilterForm(request.GET)

    if form.is_valid():
        cd = form.cleaned_data

        if cd["origin"]:
            offers = offers.filter(
                airport__icontains=airport_search_term(cd["origin"])
            )

        if cd["destination"]:
            offers = offers.filter(
                airport2__icontains=airport_search_term(cd["destination"])
            )

        if cd["date"]:
            offers = offers.filter(date=cd["date"])

    page = Paginator(
        offers.order_by("date", "-created_at"), LISTINGS_PER_PAGE
    ).get_page(request.GET.get("page"))

    return render(request, "posts/offres.html", {
        "offers": page,
        "form": form,
        "querystring": _querystring_without(request, "page"),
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

                messages.success(request, "Votre demande d'envoi a été publiée.")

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
                    "Votre demande d'accompagnement a été publiée."
                )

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

    page = Paginator(
        demandes.order_by("date", "-created_at"), LISTINGS_PER_PAGE
    ).get_page(request.GET.get("page"))

    # Elderly assistance requests have their own pages ("epage") so that
    # browsing one list does not reset the other.
    elderly_requests = _with_owner_rating(ElderlyRequest.objects).filter(
        flight_date__gte=today
    ).order_by("flight_date", "heure")

    elderly_page = Paginator(
        elderly_requests, LISTINGS_PER_PAGE
    ).get_page(request.GET.get("epage"))

    return render(request, "posts/demandes.html", {
        "demandes": page,
        "elderly_requests": elderly_page,
        "form": form,
        "querystring": _querystring_without(request, "page"),
        "elderly_querystring": _querystring_without(request, "epage"),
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
        messages.success(request, "Votre offre a été modifiée.")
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

    return render(request, "posts/my_listings.html", {
        "package_requests": package_requests,
        "travel_offers": travel_offers,
        "elderly_requests": elderly_requests,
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
        messages.success(request, "Votre demande a été modifiée.")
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
        messages.success(request, "Votre offre a été supprimée.")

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
        messages.success(request, "Votre demande a été supprimée.")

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
            "Votre demande d'accompagnement a été modifiée."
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
            "Votre demande d'accompagnement a été supprimée."
        )

    return redirect("my_listings")


# Everything that differs between the three kinds of reportable listing.
REPORTABLE = {
    "offer": {"model": TravelOffer, "field": "travel_offer", "listing_page": "offres"},
    "request": {"model": PackageRequest, "field": "package_request", "listing_page": "demandes"},
    "elderly": {"model": ElderlyRequest, "field": "elderly_request", "listing_page": "demandes"},
}


def _announcement_title(post_type, announcement):
    if post_type == "offer":
        return f"{announcement.airport} → {announcement.airport2}"
    if post_type == "request":
        return announcement.description
    return f"Accompagnement depuis {announcement.airport}"


@login_required
def report_post(request, post_type, post_id):

    config = REPORTABLE.get(post_type)
    if config is None:
        raise Http404("Type d'annonce introuvable.")

    announcement = get_object_or_404(config["model"], id=post_id)
    listing_page = config["listing_page"]

    context = {
        "announcement_title": _announcement_title(post_type, announcement),
        "listing_page": listing_page,
    }

    # Prevent users from reporting their own announcements
    if announcement.user == request.user:
        messages.error(request, "Vous ne pouvez pas signaler votre propre annonce.")
        return redirect(listing_page)

    already_reported = Report.objects.filter(
        reporter=request.user,
        **{config["field"]: announcement}
    ).exists()

    if already_reported:
        messages.info(request, "Vous avez déjà signalé cette annonce.")
        return redirect(listing_page)

    if request.method == "POST":

        reason = request.POST.get("reason")
        description = request.POST.get("description", "").strip()

        # Keep what the person typed if the form has to be shown again.
        context["selected_reason"] = reason
        context["description"] = description

        if reason not in dict(Report.REASON_CHOICES):
            messages.error(request, "Veuillez sélectionner un motif.")

        elif len(description) > 1000:
            messages.error(request, "Votre description ne peut pas dépasser 1000 caractères.")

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
                messages.info(request, "Vous avez déjà signalé cette annonce.")
                return redirect(listing_page)

            messages.success(request, "Votre signalement a bien été envoyé. Merci de votre vigilance.")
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
        announcement_label = "Offre de voyage"

    elif post_type == "package":
        announcement = get_object_or_404(
            PackageRequest.objects.select_related("user"),
            pk=post_id,
            date__gte=today,
            user__is_active=True,
        )
        announcement_label = "Demande de colis"

    elif post_type == "elderly":
        announcement = get_object_or_404(
            ElderlyRequest.objects.select_related("user"),
            pk=post_id,
            flight_date__gte=today,
            user__is_active=True,
        )
        announcement_label = "Demande d'accompagnement"

    else:
        raise Http404("Type d'annonce introuvable.")

    return render(request, "posts/announcement_detail.html", {
        "announcement": announcement,
        "announcement_type": post_type,
        "announcement_label": announcement_label,
    })
