from django import forms
from django.utils import timezone

from .models import ElderlyRequest, PackageRequest, TravelOffer

PAST_DATE_MESSAGE = "La date ne peut pas être dans le passé."


def _same_place(first, second):
    return (first or "").strip().casefold() == (second or "").strip().casefold()


class FutureDateMixin:
    """Refuse a past date, but only when the date is being set or changed,
    so the other fields of an existing listing can still be edited."""

    date_field_name = "date"

    def _check_future_date(self):
        name = self.date_field_name
        value = self.cleaned_data.get(name)
        if value and name in self.changed_data and value < timezone.localdate():
            raise forms.ValidationError(PAST_DATE_MESSAGE)
        return value

    def clean_date(self):
        return self._check_future_date()


class TravelOfferForm(FutureDateMixin, forms.ModelForm):

    class Meta:
        model = TravelOffer
        fields = [
            "date",
            "airport",
            "airport2",
            "departure",
            "poids",
            "elder",
            "flight_number",
        ]
        labels = {
            "date": "Date du voyage",
            "airport": "Aéroport de départ",
            "airport2": "Aéroport d'arrivée",
            "departure": "Heure de départ",
            "poids": "Poids maximal",
            "elder": "Accompagnement",
            "flight_number": "Numéro de vol",
        }

    def clean(self):
        cleaned_data = super().clean()

        elder = cleaned_data.get("elder")
        flight_number = (cleaned_data.get("flight_number") or "").strip()

        if elder and not flight_number:
            self.add_error(
                "flight_number",
                "Le numéro de vol est obligatoire pour proposer un accompagnement."
            )

        if not elder:
            cleaned_data["flight_number"] = ""

        airport = cleaned_data.get("airport")
        airport2 = cleaned_data.get("airport2")
        if airport and airport2 and _same_place(airport, airport2):
            self.add_error("airport2", "L'aéroport d'arrivée doit être différent de l'aéroport de départ.")

        return cleaned_data


class PackageRequestForm(FutureDateMixin, forms.ModelForm):
    class Meta:
        model = PackageRequest
        fields = ["description", "poids", "depart", "destination", "date"]
        labels = {
            "description": "Nom de l'article",
            "poids": "Poids",
            "depart": "Aéroport de départ",
            "destination": "Aéroport d'arrivée",
            "date": "Date limite",
        }

    def clean(self):
        cleaned_data = super().clean()
        depart = cleaned_data.get("depart")
        destination = cleaned_data.get("destination")
        if depart and destination and _same_place(depart, destination):
            self.add_error("destination", "La destination doit être différente de la ville de départ.")
        return cleaned_data


class ListingFilterForm(forms.Form):
    origin = forms.CharField(label="Ville de départ", required=False, max_length=100)
    destination = forms.CharField(label="Destination", required=False, max_length=100)
    date = forms.DateField(label="Date", required=False)


class ElderlyRequestForm(FutureDateMixin, forms.ModelForm):

    date_field_name = "flight_date"

    class Meta:
        model = ElderlyRequest

        fields = [
            "flight_date",
            "heure",
            "airport",
            "flight_number",
            "details",
        ]

        labels = {
            "flight_date": "Date du vol",
            "heure": "Heure du vol",
            "airport": "Aéroport",
            "flight_number": "Numéro du vol",
            "details": "Détails à ajouter",
        }

        widgets = {
            # Explicit formats: <input type="date"> and <input type="time">
            # only accept ISO values, whatever the site language is.
            "flight_date": forms.DateInput(
                attrs={"type": "date"},
                format="%Y-%m-%d",
            ),

            "heure": forms.TimeInput(
                attrs={"type": "time"},
                format="%H:%M",
            ),

            "airport": forms.TextInput(
                attrs={
                    "placeholder": "Ville ou aéroport, ex. : Paris",
                    "data-airport-picker": "",
                }
            ),

            "flight_number": forms.TextInput(
                attrs={"placeholder": "Numéro du vol"}
            ),

            "details": forms.Textarea(
                attrs={
                    "rows": 5,
                    "placeholder": (
                        "Précisez le type d'accompagnement souhaité : "
                        "aide à l'enregistrement, au dépôt des bagages, "
                        "au contrôle de sécurité ou pendant le trajet "
                        "jusqu'à l'arrivée.\n\n"
                        "Vous pouvez également mentionner les besoins "
                        "pratiques que l'accompagnateur devrait connaître."
                    ),
                }
            ),

        }

    # Previously this method was indented inside Meta, so Django never ran it.
    def clean_flight_date(self):
        return self._check_future_date()
