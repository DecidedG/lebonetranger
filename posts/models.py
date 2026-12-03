from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from .pricing import CURRENCY_CHOICES, format_money

# Weight limits shared by offers and package requests (kilograms).
MIN_WEIGHT_KG = 0.1
MAX_WEIGHT_KG = 100

weight_validators = [
    MinValueValidator(MIN_WEIGHT_KG, message=_("Le poids doit être d'au moins 0,1 kg.")),
    MaxValueValidator(MAX_WEIGHT_KG, message=_("Le poids ne peut pas dépasser 100 kg.")),
]

# Optional free text shown on the listing ("anything else to know?").
NOTES_MAX_LENGTH = 500

# The first flight. Older listings may hold several numbers: "AC870, ME212".
FLIGHT_NUMBERS_MAX_LENGTH = 100
# A connecting flight, leaving from a layover.
FLIGHT_NUMBER_MAX_LENGTH = 20


class RouteMixin:
    """Shared by trips and accompaniment requests: a departure (airport), an
    arrival (airport2) and up to two layovers (stopover1, stopover2), each with
    the number of the connecting flight that leaves from it."""

    @property
    def stopovers(self):
        return [stop for stop in (self.stopover1, self.stopover2) if stop]

    @property
    def stop_count(self):
        return len(self.stopovers)

    @property
    def route_points(self):
        """Every airport in flying order, layovers included."""
        return [p for p in [self.airport, *self.stopovers, self.airport2] if p]

    @property
    def route_parts(self):
        """The same, marked as layover or not, for display."""
        last = len(self.route_points) - 1
        return [{"name": p, "stop": 0 < i < last} for i, p in enumerate(self.route_points)]

    @property
    def flight_numbers(self):
        """Every flight in flying order: the first one, then the connecting ones."""
        first = [n.strip() for n in (self.flight_number or "").replace(";", ",").split(",") if n.strip()]
        connecting = [n for n in (self.stopover1_flight, self.stopover2_flight) if n]
        return first + connecting

    @property
    def flights_display(self):
        return ", ".join(self.flight_numbers)


def _money_field():
    return models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)


def _currency_field():
    return models.CharField(max_length=3, choices=CURRENCY_CHOICES, default="EUR")


class PackageRequest(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)

    description = models.CharField(max_length=200)
    poids = models.FloatField(validators=weight_validators)
    depart = models.CharField(max_length=100)
    destination = models.CharField(max_length=100)
    date = models.DateField()
    notes = models.TextField(max_length=NOTES_MAX_LENGTH, blank=True)

    # "Je suis prêt(e) à payer": an optional budget, or "à discuter".
    willing_to_pay = models.BooleanField(default=False)
    budget = _money_field()
    currency = _currency_field()
    budget_negotiable = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["date"], name="packagerequest_date_idx")]

    @property
    def budget_label(self):
        """'Prêt(e) à payer · 30 €', '… · à discuter', or '' for mutual help."""
        if not self.willing_to_pay:
            return ""
        parts = [gettext("Prêt(e) à payer")]
        if self.budget:
            parts.append(format_money(self.budget, self.currency))
        if self.budget_negotiable:
            parts.append(gettext("à discuter"))
        return " · ".join(parts)


class ElderlyRequest(RouteMixin, models.Model):
    flight_date = models.DateField()
    heure = models.TimeField()
    airport = models.CharField(max_length=200)
    # Blank only for requests published before the arrival became required.
    airport2 = models.CharField(max_length=200, blank=True)
    stopover1 = models.CharField(max_length=200, blank=True)
    stopover2 = models.CharField(max_length=200, blank=True)
    flight_number = models.CharField(max_length=FLIGHT_NUMBERS_MAX_LENGTH)
    stopover1_flight = models.CharField(max_length=FLIGHT_NUMBER_MAX_LENGTH, blank=True)
    stopover2_flight = models.CharField(max_length=FLIGHT_NUMBER_MAX_LENGTH, blank=True)
    # With layovers: is help on only part of the journey useful too?
    partial_ok = models.BooleanField(default=True)

    details = models.TextField(
        max_length=1500,
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE
    )

    class Meta:
        indexes = [models.Index(fields=["flight_date"], name="elderlyrequest_date_idx")]


class ServiceListing(models.Model):
    """Services that are not a parcel or an accompaniment: buying something and
    bringing it back, a document within France, an airport pickup or handover,
    welcoming a newcomer, carpooling, or anything else. Offer or request."""

    OFFER = "offer"
    REQUEST = "request"
    KIND_CHOICES = [(OFFER, _("Je propose")), (REQUEST, _("Je cherche"))]

    SHOPPING = "shopping"
    DOCUMENT = "document"
    AIRPORT = "airport"
    WELCOME = "welcome"
    CARPOOL = "carpool"
    OTHER = "other"
    CATEGORY_CHOICES = [
        (SHOPPING, _("Achat à rapporter")),
        (DOCUMENT, _("Document (France)")),
        (AIRPORT, _("Aéroport : récupération ou remise")),
        (WELCOME, _("Accueil à l'arrivée")),
        (CARPOOL, _("Covoiturage")),
        (OTHER, _("Autre")),
    ]
    CATEGORY_ICONS = {
        SHOPPING: "package", DOCUMENT: "mail", AIRPORT: "plane",
        WELCOME: "users", CARPOOL: "car", OTHER: "edit",
    }
    # Types whose description must be filled in (offer and request).
    DESCRIPTION_REQUIRED = {SHOPPING, AIRPORT, WELCOME, OTHER}
    # Types with one place (an airport or a city) instead of a route.
    SINGLE_PLACE = {AIRPORT, WELCOME}
    # Types a member can offer ("Je propose"); the others can only be asked for.
    OFFER_CATEGORIES = {CARPOOL, OTHER}

    PICKUP = "pickup"
    DROPOFF = "dropoff"
    DIRECTION_CHOICES = [(PICKUP, _("Récupération")), (DROPOFF, _("Remise"))]

    PAYER_ON_DELIVERY = "on_delivery"
    PAYER_BEFORE = "before"
    PAYER_CHOICES = [
        (PAYER_ON_DELIVERY, _("Remboursé à la remise")),
        (PAYER_BEFORE, _("Payé avant l'achat")),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="services")
    kind = models.CharField(max_length=10, choices=KIND_CHOICES, default=REQUEST)
    category = models.CharField(max_length=10, choices=CATEGORY_CHOICES)
    custom_category = models.CharField(max_length=60, blank=True)
    title = models.CharField(max_length=120)
    description = models.TextField(max_length=1500, blank=True)

    depart = models.CharField(max_length=100, blank=True)
    destination = models.CharField(max_length=100, blank=True)
    date = models.DateField()
    time = models.TimeField(null=True, blank=True)

    seats = models.PositiveSmallIntegerField(null=True, blank=True)
    item_value = _money_field()
    purchase_payer = models.CharField(max_length=12, choices=PAYER_CHOICES, blank=True)
    airport_direction = models.CharField(max_length=10, choices=DIRECTION_CHOICES, blank=True)
    hand_delivery = models.BooleanField(default=True)

    # Offers: free (mutual help / for carpooling: no cost share) or paid; requests:
    # "willing to pay". Amount optional, or "à discuter".
    paid = models.BooleanField(default=False)
    price = _money_field()
    currency = _currency_field()
    price_negotiable = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["date"], name="servicelisting_date_idx")]

    @property
    def is_offer(self):
        return self.kind == self.OFFER

    @property
    def category_label(self):
        if self.category == self.OTHER and self.custom_category:
            return self.custom_category
        return self.get_category_display()

    @property
    def category_icon(self):
        return self.CATEGORY_ICONS.get(self.category, "edit")

    @property
    def has_route(self):
        return self.category not in self.SINGLE_PLACE

    @property
    def price_label(self):
        carpool = self.category == self.CARPOOL
        if self.is_offer:
            if not self.paid:
                return gettext("Gratuit") if not carpool else gettext("Gratuit (entraide)")
            prefix = gettext("Participation aux frais") if carpool else ""
        else:
            if not self.paid:
                return ""
            prefix = gettext("Prêt(e) à payer")
        parts = [prefix] if prefix else []
        if self.price:
            amount = format_money(self.price, self.currency)
            parts.append(gettext("%(price)s/place") % {"price": amount} if carpool else amount)
        if self.price_negotiable or not self.price:
            parts.append(gettext("à discuter"))
        return " · ".join(parts)


class TicketListing(RouteMixin, models.Model):
    """Plane tickets passed on between members, or looked for. Only flight
    details and a price: never a booking reference."""

    SELL = "sell"
    SEEK = "seek"
    KIND_CHOICES = [(SELL, _("Je cède un billet")), (SEEK, _("Je cherche un billet"))]

    CABIN_CHOICES = [
        ("economy", _("Économique")),
        ("premium", _("Premium économique")),
        ("business", _("Affaires")),
        ("first", _("Première")),
    ]
    BAGGAGE_CHOICES = [
        ("cabin", _("Bagage cabine seulement")),
        ("one", _("1 bagage en soute")),
        ("two", _("2 bagages en soute")),
    ]
    NAME_CONFIRMED = "confirmed"
    NAME_TO_CHECK = "to_check"
    NAME_CHANGE_CHOICES = [
        (NAME_CONFIRMED, _("Changement de nom confirmé par la compagnie")),
        (NAME_TO_CHECK, _("Changement de nom à vérifier")),
    ]
    MAX_TICKETS = 9

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tickets")
    kind = models.CharField(max_length=4, choices=KIND_CHOICES, default=SELL)

    airport = models.CharField(max_length=200)
    airport2 = models.CharField(max_length=200)
    stopover1 = models.CharField(max_length=200, blank=True)
    stopover2 = models.CharField(max_length=200, blank=True)
    stopover1_flight = models.CharField(max_length=FLIGHT_NUMBER_MAX_LENGTH, blank=True)
    stopover2_flight = models.CharField(max_length=FLIGHT_NUMBER_MAX_LENGTH, blank=True)

    date = models.DateField()
    time = models.TimeField(null=True, blank=True)
    flexible_dates = models.BooleanField(default=False)
    airline = models.CharField(max_length=60, blank=True)
    flight_number = models.CharField(max_length=FLIGHT_NUMBER_MAX_LENGTH, blank=True)
    cabin = models.CharField(max_length=10, choices=CABIN_CHOICES, default="economy")
    baggage = models.CharField(max_length=5, choices=BAGGAGE_CHOICES, blank=True)
    tickets = models.PositiveSmallIntegerField(default=1)
    name_change = models.CharField(max_length=10, choices=NAME_CHANGE_CHOICES, blank=True)

    # Sellers: the resale price (or "à discuter"); seekers: an optional maximum budget.
    price = _money_field()
    currency = _currency_field()
    price_negotiable = models.BooleanField(default=False)
    description = models.TextField(max_length=1000, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["date"], name="ticketlisting_date_idx")]

    @property
    def is_sale(self):
        return self.kind == self.SELL

    @property
    def price_label(self):
        if self.is_sale:
            parts = [format_money(self.price, self.currency)] if self.price else []
        else:
            parts = [gettext("Budget max. %(price)s") % {"price": format_money(self.price, self.currency)}] if self.price else []
        if self.price_negotiable or (self.is_sale and not self.price):
            parts.append(gettext("à discuter"))
        return " · ".join(parts)


class TravelOffer(RouteMixin, models.Model):
    PRICE_FREE = "free"
    PRICE_PER_KG = "per_kg"
    PRICE_FLAT = "flat"
    PRICE_CHOICES = [
        (PRICE_FREE, _("Gratuit (entraide)")),
        (PRICE_PER_KG, _("Par kg")),
        (PRICE_FLAT, _("Forfait par colis")),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    date = models.DateField()
    airport = models.CharField(max_length=200)
    airport2 = models.CharField(max_length=200)
    stopover1 = models.CharField(max_length=200, blank=True)
    stopover2 = models.CharField(max_length=200, blank=True)
    stopover1_flight = models.CharField(max_length=FLIGHT_NUMBER_MAX_LENGTH, blank=True)
    stopover2_flight = models.CharField(max_length=FLIGHT_NUMBER_MAX_LENGTH, blank=True)
    departure = models.TimeField()
    poids = models.FloatField(validators=weight_validators)
    # Free mutual help by default; or a price per kg / per parcel, possibly "à discuter".
    price_mode = models.CharField(max_length=10, choices=PRICE_CHOICES, default=PRICE_FREE)
    price = _money_field()
    currency = _currency_field()
    price_negotiable = models.BooleanField(default=False)
    elder = models.BooleanField(default=False)
    flight_number = models.CharField(max_length=FLIGHT_NUMBERS_MAX_LENGTH, blank=True)
    notes = models.TextField(max_length=NOTES_MAX_LENGTH, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["date"], name="traveloffer_date_idx")]

    @property
    def is_paid(self):
        return self.price_mode != self.PRICE_FREE

    @property
    def price_label(self):
        """'Gratuit', '10 €/kg', 'Forfait 25 €', '10 €/kg · à discuter', 'Prix à discuter'."""
        if not self.is_paid:
            return gettext("Gratuit")
        if not self.price:
            return gettext("Prix à discuter")
        amount = format_money(self.price, self.currency)
        if self.price_mode == self.PRICE_PER_KG:
            label = gettext("%(price)s/kg") % {"price": amount}
        else:
            label = gettext("Forfait %(price)s") % {"price": amount}
        if self.price_negotiable:
            label += " · " + gettext("à discuter")
        return label


class RouteAlert(models.Model):
    """"Tell me when someone posts this route", saved from a search."""

    WANT_TRIPS = "trips"
    WANT_REQUESTS = "requests"
    WANT_CHOICES = [
        (WANT_TRIPS, _("Un voyageur fait ce trajet")),
        (WANT_REQUESTS, _("Quelqu'un a un envoi sur ce trajet")),
    ]
    MAX_PER_USER = 10

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="route_alerts")
    depart = models.CharField(max_length=100)
    destination = models.CharField(max_length=100)
    want = models.CharField(max_length=10, choices=WANT_CHOICES)
    created_at = models.DateTimeField(auto_now_add=True)
    last_sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "depart", "destination", "want"],
                name="one_alert_per_route",
            ),
        ]

    def __str__(self):
        return f"{self.user} · {self.depart} → {self.destination} ({self.want})"


# The announcement a report is about: exactly one of these is filled in.
REPORT_TARGETS = ["package_request", "travel_offer", "elderly_request", "service_listing", "ticket_listing"]


def _exactly_one(fields):
    condition = None
    for chosen in fields:
        part = Q(**{f"{name}__isnull": name != chosen for name in fields})
        condition = part if condition is None else condition | part
    return condition


class Report(models.Model):

    REASON_CHOICES = [
        ("fraud", _("Annonce frauduleuse ou arnaque")),
        ("false_information", _("Informations fausses ou trompeuses")),
        ("inappropriate", _("Contenu inapproprié")),
        ("prohibited", _("Annonce interdite")),
        ("other", _("Autre")),
    ]

    STATUS_CHOICES = [
        ("pending", _("En attente")),
        ("reviewed", _("Examiné")),
        ("dismissed", _("Rejeté")),
        ("actioned", _("Action prise")),
    ]

    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="submitted_reports"
    )

    package_request = models.ForeignKey(
        "posts.PackageRequest",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="reports"
    )

    travel_offer = models.ForeignKey(
        "posts.TravelOffer",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="reports"
    )

    ticket_listing = models.ForeignKey(
        "TicketListing",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="reports"
    )

    service_listing = models.ForeignKey(
        "ServiceListing",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="reports"
    )

    elderly_request = models.ForeignKey(
        "posts.ElderlyRequest",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="reports"
    )

    reason = models.CharField(
        max_length=30,
        choices=REASON_CHOICES
    )

    description = models.TextField(
        blank=True,
        max_length=1000
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=_exactly_one(REPORT_TARGETS),
                name="report_exactly_one_announcement"
            ),

            models.UniqueConstraint(
                fields=["reporter", "ticket_listing"],
                condition=Q(ticket_listing__isnull=False),
                name="unique_reporter_ticket_listing"
            ),

            models.UniqueConstraint(
                fields=["reporter", "service_listing"],
                condition=Q(service_listing__isnull=False),
                name="unique_reporter_service_listing"
            ),

            models.UniqueConstraint(
                fields=["reporter", "package_request"],
                condition=Q(package_request__isnull=False),
                name="unique_reporter_package_request"
            ),

            models.UniqueConstraint(
                fields=["reporter", "travel_offer"],
                condition=Q(travel_offer__isnull=False),
                name="unique_reporter_travel_offer"
            ),

            models.UniqueConstraint(
                fields=["reporter", "elderly_request"],
                condition=Q(elderly_request__isnull=False),
                name="unique_reporter_elderly_request"
            ),
        ]

        ordering = ["-created_at"]

    def __str__(self):
        return f"Report by {self.reporter.username} - {self.reason}"
