from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

# Weight limits shared by offers and package requests (kilograms).
MIN_WEIGHT_KG = 0.1
MAX_WEIGHT_KG = 100

weight_validators = [
    MinValueValidator(MIN_WEIGHT_KG, message="Le poids doit être d'au moins 0,1 kg."),
    MaxValueValidator(MAX_WEIGHT_KG, message="Le poids ne peut pas dépasser 100 kg."),
]


class PackageRequest(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)

    description = models.CharField(max_length=200)
    poids = models.FloatField(validators=weight_validators)
    depart = models.CharField(max_length=100)
    destination = models.CharField(max_length=100)
    date = models.DateField()

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["date"], name="packagerequest_date_idx")]


class ElderlyRequest(models.Model):
    flight_date = models.DateField()
    heure = models.TimeField()
    airport = models.CharField(max_length=200)
    flight_number = models.CharField(max_length=50)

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


class TravelOffer(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    date = models.DateField()
    airport = models.CharField(max_length=200)
    airport2 = models.CharField(max_length=200)
    departure = models.TimeField()
    poids = models.FloatField(validators=weight_validators)
    elder = models.BooleanField(default=False)
    flight_number = models.CharField(max_length=50, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["date"], name="traveloffer_date_idx")]


class Report(models.Model):

    REASON_CHOICES = [
        ("fraud", "Annonce frauduleuse ou arnaque"),
        ("false_information", "Informations fausses ou trompeuses"),
        ("inappropriate", "Contenu inapproprié"),
        ("prohibited", "Annonce interdite"),
        ("other", "Autre"),
    ]

    STATUS_CHOICES = [
        ("pending", "En attente"),
        ("reviewed", "Examiné"),
        ("dismissed", "Rejeté"),
        ("actioned", "Action prise"),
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
                condition=(
                    Q(package_request__isnull=False, travel_offer__isnull=True, elderly_request__isnull=True)
                    | Q(package_request__isnull=True, travel_offer__isnull=False, elderly_request__isnull=True)
                    | Q(package_request__isnull=True, travel_offer__isnull=True, elderly_request__isnull=False)
                ),
                name="report_exactly_one_announcement"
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
