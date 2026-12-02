from django import forms
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .models import NOTES_MAX_LENGTH, ElderlyRequest, PackageRequest, TravelOffer
from .pricing import MAX_PRICE

PAST_DATE_MESSAGE = _("La date ne peut pas être dans le passé.")


def _same_place(first, second):
    return (first or "").strip().casefold() == (second or "").strip().casefold()


def _notes_widget(placeholder):
    return forms.Textarea(attrs={
        "rows": 3,
        "maxlength": NOTES_MAX_LENGTH,
        "placeholder": placeholder,
    })


def normalize_flight_numbers(value):
    """'ac 870 ; me212' -> 'AC870, ME212': one number per leg, tidy and upper-case."""
    parts = (value or "").replace(";", ",").replace("/", ",").replace("+", ",").split(",")
    return ", ".join("".join(part.split()).upper() for part in parts if part.strip())


class RouteFormMixin:
    """Departure (airport), arrival (airport2) and up to two optional layovers,
    each with the number of the connecting flight that leaves from it."""

    def _clean_route(self, cleaned_data, need_connecting_flights=False):
        stops = []
        for n in (1, 2):
            stop = (cleaned_data.get(f"stopover{n}") or "").strip()
            flight = normalize_flight_numbers(cleaned_data.get(f"stopover{n}_flight"))
            if stop:  # a connecting flight without its layover is dropped
                stops.append((n, stop, flight))
        # A second layover alone simply becomes the first one, with its flight.
        for i, n in enumerate((1, 2)):
            stop, flight = stops[i][1:] if i < len(stops) else ("", "")
            cleaned_data[f"stopover{n}"] = stop
            cleaned_data[f"stopover{n}_flight"] = flight if need_connecting_flights else ""
            if stop and need_connecting_flights and not flight:
                self.add_error(f"stopover{n}_flight", _("Indiquez le numéro du vol de correspondance."))

        airport = cleaned_data.get("airport")
        airport2 = cleaned_data.get("airport2")
        if airport and airport2 and _same_place(airport, airport2):
            self.add_error("airport2", _("L'aéroport d'arrivée doit être différent de l'aéroport de départ."))

        for name in ("stopover1", "stopover2"):
            stop = cleaned_data.get(name)
            if not stop:
                continue
            if _same_place(stop, airport) or _same_place(stop, airport2):
                self.add_error(name, _("L'escale doit être différente du départ et de l'arrivée."))
        if cleaned_data.get("stopover2") and _same_place(cleaned_data.get("stopover1"), cleaned_data["stopover2"]):
            self.add_error("stopover2", _("Les deux escales doivent être différentes."))

        if "flight_number" in cleaned_data:
            cleaned_data["flight_number"] = normalize_flight_numbers(cleaned_data["flight_number"])
        return cleaned_data


def _optional_currency(form):
    form.fields["currency"].required = False


def _default_currency(cleaned_data):
    if not cleaned_data.get("currency"):
        cleaned_data["currency"] = "EUR"


def _check_amount(form, field, value):
    if value is not None and not (0 < value <= MAX_PRICE):
        form.add_error(field, _("Indiquez un montant entre 0,01 et 100 000."))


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


class TravelOfferForm(RouteFormMixin, PlainInitialMixin, FutureDateMixin, forms.ModelForm):
    # "Gratuit (entraide)" or "Payant"; when paid, per kg or a flat price per parcel.
    price_kind = forms.ChoiceField(
        label=_("Rémunération"), required=False,
        choices=[("free", _("Gratuit (entraide)")), ("paid", _("Payant"))],
    )
    price_unit = forms.ChoiceField(
        label=_("Type de prix"), required=False,
        choices=[(TravelOffer.PRICE_PER_KG, _("par kg")), (TravelOffer.PRICE_FLAT, _("forfait par colis"))],
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _optional_currency(self)
        mode = self.instance.price_mode if self.instance.pk else TravelOffer.PRICE_FREE
        self.initial.setdefault("price_kind", "free" if mode == TravelOffer.PRICE_FREE else "paid")
        self.initial.setdefault("price_unit", TravelOffer.PRICE_FLAT if mode == TravelOffer.PRICE_FLAT
                                else TravelOffer.PRICE_PER_KG)

    def _clean_price(self, cleaned_data):
        _default_currency(cleaned_data)
        if cleaned_data.get("price_kind") != "paid":
            self._price_mode = TravelOffer.PRICE_FREE
            cleaned_data["price"] = None
            cleaned_data["price_negotiable"] = False
            return
        self._price_mode = cleaned_data.get("price_unit") or TravelOffer.PRICE_PER_KG
        price = cleaned_data.get("price")
        _check_amount(self, "price", price)
        if price is None and not cleaned_data.get("price_negotiable") and "price" not in self.errors:
            self.add_error("price", _("Indiquez un prix ou cochez « Prix à discuter »."))

    def save(self, commit=True):
        offer = super().save(commit=False)
        offer.price_mode = getattr(self, "_price_mode", TravelOffer.PRICE_FREE)
        if commit:
            offer.save()
        return offer

    class Meta:
        model = TravelOffer
        fields = [
            "date",
            "airport",
            "airport2",
            "stopover1",
            "stopover1_flight",
            "stopover2",
            "stopover2_flight",
            "departure",
            "poids",
            "price",
            "currency",
            "price_negotiable",
            "elder",
            "flight_number",
            "notes",
        ]
        labels = {
            "date": _("Date du voyage"),
            "airport": _("Aéroport de départ"),
            "airport2": _("Aéroport d'arrivée"),
            "stopover1": _("Escale"),
            "stopover1_flight": _("Vol de correspondance"),
            "stopover2": _("Deuxième escale"),
            "stopover2_flight": _("Vol de correspondance"),
            "departure": _("Heure de départ"),
            "poids": _("Poids maximal"),
            "price": _("Prix"),
            "currency": _("Devise"),
            "price_negotiable": _("Prix à discuter"),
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

        self._clean_price(cleaned_data)

        # Flight numbers only matter to families looking for a companion.
        return self._clean_route(cleaned_data, need_connecting_flights=bool(elder))


class PackageRequestForm(PlainInitialMixin, FutureDateMixin, forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _optional_currency(self)
    class Meta:
        model = PackageRequest
        fields = ["description", "poids", "depart", "destination", "date",
                  "willing_to_pay", "budget", "currency", "budget_negotiable", "notes"]
        labels = {
            "description": _("Nom de l'article"),
            "poids": _("Poids"),
            "depart": _("Aéroport de départ"),
            "destination": _("Aéroport d'arrivée"),
            "date": _("Date limite"),
            "willing_to_pay": _("Je suis prêt(e) à payer pour ce service"),
            "budget": _("Budget"),
            "currency": _("Devise"),
            "budget_negotiable": _("À discuter"),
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

        _default_currency(cleaned_data)
        if cleaned_data.get("willing_to_pay"):
            _check_amount(self, "budget", cleaned_data.get("budget"))
        else:
            cleaned_data["budget"] = None
            cleaned_data["budget_negotiable"] = False
        return cleaned_data


class ListingFilterForm(forms.Form):
    origin = forms.CharField(label=_("Ville de départ"), required=False, max_length=100)
    destination = forms.CharField(label=_("Destination"), required=False, max_length=100)
    date = forms.DateField(label=_("Date"), required=False)
    price = forms.ChoiceField(
        label=_("Prix"), required=False,
        choices=[("", _("Tous")), ("free", _("Gratuit")), ("paid", _("Payant"))],
    )


class ElderlyRequestForm(RouteFormMixin, PlainInitialMixin, FutureDateMixin, forms.ModelForm):

    date_field_name = "flight_date"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Optional in the database only for requests published before it existed.
        self.fields["airport2"].required = True

    def clean(self):
        cleaned_data = self._clean_route(super().clean(), need_connecting_flights=True)
        if not cleaned_data.get("stopover1"):
            # Only meaningful with layovers; keep the friendly default otherwise.
            cleaned_data["partial_ok"] = True
        return cleaned_data

    class Meta:
        model = ElderlyRequest

        fields = [
            "flight_date",
            "heure",
            "airport",
            "airport2",
            "stopover1",
            "stopover1_flight",
            "stopover2",
            "stopover2_flight",
            "flight_number",
            "partial_ok",
            "details",
        ]

        labels = {
            "flight_date": _("Date du vol"),
            "heure": _("Heure du vol"),
            "airport": _("Aéroport de départ"),
            "airport2": _("Aéroport d'arrivée"),
            "stopover1": _("Escale"),
            "stopover1_flight": _("Vol de correspondance"),
            "stopover2": _("Deuxième escale"),
            "stopover2_flight": _("Vol de correspondance"),
            "flight_number": _("Numéro du vol"),
            "partial_ok": _("Une aide sur une partie du trajet me convient aussi"),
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
