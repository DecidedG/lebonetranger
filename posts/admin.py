from django.contrib import admin

from .models import ElderlyRequest, PackageRequest, Report, TravelOffer


@admin.register(TravelOffer)
class TravelOfferAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "airport", "airport2", "date", "poids", "elder", "created_at")
    list_filter = ("elder", "date")
    search_fields = ("user__username", "airport", "airport2")


@admin.register(PackageRequest)
class PackageRequestAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "depart", "destination", "date", "poids", "created_at")
    list_filter = ("date",)
    search_fields = ("user__username", "depart", "destination", "description")


@admin.register(ElderlyRequest)
class ElderlyRequestAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "airport", "flight_date", "heure", "flight_number", "created_at")
    list_filter = ("flight_date",)
    search_fields = ("user__username", "airport", "flight_number")


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):

    list_display = (
        "id",
        "reporter",
        "reason",
        "status",
        "travel_offer",
        "package_request",
        "elderly_request",
        "created_at",
    )

    list_filter = (
        "status",
        "reason",
        "created_at",
    )

    search_fields = (
        "reporter__username",
        "description",
    )

    readonly_fields = ("created_at",)

    list_editable = ("status",)

    ordering = ("-created_at",)
