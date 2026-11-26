from django import forms
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .models import NOTES_MAX_LENGTH, ElderlyRequest, PackageRequest, TravelOffer

PAST_DATE_MESSAGE = _("La date ne peut pas être dans le passé.")


def _same_place(first, second):
    return (first or "").strip().casefold() == (second or "").strip().casefold()


def _notes_widget(placeholder):
    return forms.Textarea(attrs={
        "rows": 3,
        "maxlength": NOTES_MAX_LENGTH,
        "placeholder": placeholder,
    })


class PlainInitialMixin:
    """When editing, pre-fill dates, times and numbers in the plain format the
    inputs and date pickers expect (2026-12-04, 14:05, 5.0), whatever the
    site language, so templates can always print form.<field>.value."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            for name, value in self.initial.items():
                if hasattr(value, "isoformat") and hasattr(value, "hour"):
                    self.initial[name] = value.strftime("%H:%M")
                elif hasattr(value, "isoformat"):
                    self.initial[name] = value.isoformat()
                elif isinstance(value, float):
                    self.initial[name] = repr(value)


class FutureDateMixin:
    """Refuse a past date, but only when the date is being set or changed,
    so the other fields of an existing listing can still be edited."""

    date_field_name = "date"

    def _check_future_date(self):
        name = self.date_field_name
        value = self.cleaned_data.get(name)
        saved = getattr(self.instance, name, None) if self.instance.pk else None
        if value and value != saved and value < timezone.localdate():
            raise forms.ValidationError(PAST_DATE_MESSAGE)
        return value

    def clean_date(self):
        return self._check_future_date()


class TravelOfferForm(PlainInitialMixin, FutureDateMixin, forms.ModelForm):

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
            "notes",
        ]
        labels = {
            "date": _("Date du voyage"),
            "airport": _("Aéroport de départ"),
            "airport2": _("Aéroport d'arrivée"),
            "departure": _("Heure de départ"),
            "poids": _("Poids maximal"),
            "elder": _("Accompagnement"),
            "flight_number": _("Numéro de vol"),
            "notes": _("Informations complémentaires"),
        }
        widgets = {
            "notes": _notes_widget(_(
                "Ex. : pas de liquides, je peux récupérer le colis à Paris 15e, "
                "remise à l'arrivée à l'aéroport…"
            )),
        }

    def clean(self):
        cleaned_data = super().clean()

        elder = cleaned_data.get("elder")
        flight_number = (cleaned_data.get("flight_number") or "").strip()

        if elder and not flight_number:
            self.add_error(
                "flight_number",
                _("Le numéro de vol est obligatoire pour proposer un accompagnement.")
            )

        if not elder:
            cleaned_data["flight_number"] = ""

        airport = cleaned_data.get("airport")
        airport2 = cleaned_data.get("airport2")
        if airport and airport2 and _same_place(airport, airport2):
            self.add_error("airport2", _("L'aéroport d'arrivée doit être différent de l'aéroport de départ."))

        return cleaned_data


class PackageRequestForm(PlainInitialMixin, FutureDateMixin, forms.ModelForm):
    class Meta:
        model = PackageRequest
        fields = ["description", "poids", "depart", "destination", "date", "notes"]
        labels = {
            "description": _("Nom de l'article"),
            "poids": _("Poids"),
            "depart": _("Aéroport de départ"),
            "destination": _("Aéroport d'arrivée"),
            "date": _("Date limite"),
            "notes": _("Informations complémentaires"),
        }
        widgets = {
            "notes": _notes_widget(_(
                "Ex. : dimensions du colis, fragile, où le récupérer, "
                "qui le reçoit à l'arrivée…"
            )),
        }

    def clean(self):
        cleaned_data = super().clean()
        depart = cleaned_data.get("depart")
        destination = cleaned_data.get("destination")
        if depart and destination and _same_place(depart, destination):
            self.add_error("destination", _("La destination doit être différente de la ville de départ."))
        return cleaned_data


class ListingFilterForm(forms.Form):
    origin = forms.CharField(label=_("Ville de départ"), required=False, max_length=100)
    destination = forms.CharField(label=_("Destination"), required=False, max_length=100)
    date = forms.DateField(label=_("Date"), required=False)


class ElderlyRequestForm(PlainInitialMixin, FutureDateMixin, forms.ModelForm):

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
            "flight_date": _("Date du vol"),
            "heure": _("Heure du vol"),
            "airport": _("Aéroport"),
            "flight_number": _("Numéro du vol"),
            "details": _("Détails à ajouter"),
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
                    "placeholder": _("Ville ou aéroport, ex. : Paris"),
                    "data-airport-picker": "",
                }
            ),

            "flight_number": forms.TextInput(
                attrs={"placeholder": _("Numéro du vol")}
            ),

            "details": forms.Textarea(
                attrs={
                    "rows": 5,
                    "placeholder": _(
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
