from django import forms
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .airports import airport_choices
from .models import NOTES_MAX_LENGTH, ElderlyRequest, PackageRequest, ServiceListing, TicketListing, TravelOffer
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

    def _clean_route(self, cleaned_data, need_connecting_flights=False, keep_flights=False):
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
            cleaned_data[f"stopover{n}_flight"] = flight if (need_connecting_flights or keep_flights) else ""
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


# Airports from the list that are outside France (documents stay within France).
_FOREIGN_AIRPORT_LABELS = {a["label"].casefold() for a in airport_choices() if a["country"] != "France"}

MAX_SEATS = 8


class ServiceForm(PlainInitialMixin, FutureDateMixin, forms.ModelForm):
    """Other services, offered or looked for. Which fields count depends on the type."""

    class Meta:
        model = ServiceListing
        fields = [
            "kind", "category", "custom_category", "title", "description",
            "depart", "destination", "date", "time", "seats",
            "item_value", "purchase_payer", "airport_direction", "hand_delivery",
            "paid", "price", "currency", "price_negotiable",
        ]
        labels = {
            "kind": _("Vous proposez ou vous cherchez ?"),
            "category": _("Type de service"),
            "custom_category": _("Quel service ?"),
            "title": _("Titre"),
            "description": _("Description"),
            "depart": _("Départ"),
            "destination": _("Arrivée"),
            "date": _("Date"),
            "time": _("Heure"),
            "seats": _("Places"),
            "item_value": _("Valeur approximative de l'achat"),
            "purchase_payer": _("Paiement de l'achat"),
            "airport_direction": _("Récupération ou remise"),
            "hand_delivery": _("Remise en main propre"),
            "paid": _("Payant"),
            "price": _("Prix"),
            "currency": _("Devise"),
            "price_negotiable": _("Prix à discuter"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["currency"].required = False
        self.fields["kind"].required = True
        # The form can't know the type before it's chosen, so these are checked in clean().
        for name in ("title", "date"):
            self.fields[name].required = True

    def clean(self):
        data = super().clean()
        category = data.get("category")
        offer = data.get("kind") == ServiceListing.OFFER
        if not category:
            return data

        if offer and category not in ServiceListing.OFFER_CATEGORIES:
            self.add_error("category", _("Pour une offre, choisissez Covoiturage ou Autre."))

        # "Autre": the person names the service.
        if category == ServiceListing.OTHER:
            if not (data.get("custom_category") or "").strip():
                self.add_error("custom_category", _("Indiquez de quel service il s'agit."))
        else:
            data["custom_category"] = ""

        if category in ServiceListing.DESCRIPTION_REQUIRED and not (data.get("description") or "").strip():
            self.add_error("description", _("Décrivez le service : c'est obligatoire pour ce type."))

        # Places: a route, a single airport or city, or (for "Autre") whatever fits.
        depart = (data.get("depart") or "").strip()
        destination = (data.get("destination") or "").strip()
        if category in ServiceListing.SINGLE_PLACE:
            data["destination"] = ""
            if not depart:
                self.add_error("depart", _("Indiquez la ville ou l'aéroport."))
        elif category == ServiceListing.SHOPPING:
            if not depart:
                self.add_error("depart", _("Indiquez où acheter."))
            if not destination:
                self.add_error("destination", _("Indiquez où livrer."))
        elif category == ServiceListing.DOCUMENT:
            if not depart:
                self.add_error("depart", _("Indiquez la ville de départ."))
            if not destination:
                self.add_error("destination", _("Indiquez la ville d'arrivée."))
        elif category != ServiceListing.OTHER:
            if not depart:
                self.add_error("depart", _("Indiquez le départ."))
            if not destination:
                self.add_error("destination", _("Indiquez l'arrivée."))
        if depart and destination and _same_place(depart, destination):
            self.add_error("destination", _("L'arrivée doit être différente du départ."))

        if category == ServiceListing.DOCUMENT:
            for name, value in (("depart", depart), ("destination", destination)):
                if value.casefold() in _FOREIGN_AIRPORT_LABELS:
                    self.add_error(name, _("Les documents se limitent aux trajets en France."))
        else:
            data["hand_delivery"] = True

        if category == ServiceListing.CARPOOL:
            seats = data.get("seats")
            if not seats or not 1 <= seats <= MAX_SEATS:
                self.add_error("seats", _("Indiquez un nombre de places entre 1 et 8."))
            if offer and not data.get("time"):
                self.add_error("time", _("Indiquez l'heure de départ."))
        else:
            data["seats"] = None

        if category == ServiceListing.AIRPORT:
            if not data.get("airport_direction"):
                self.add_error("airport_direction", _("Choisissez récupération ou remise."))
        else:
            data["airport_direction"] = ""
            if category != ServiceListing.CARPOOL:
                data["time"] = None

        if category == ServiceListing.SHOPPING:
            _check_amount(self, "item_value", data.get("item_value"))
        else:
            data["item_value"] = None
            data["purchase_payer"] = ""

        # Price: offers are free or paid (a price or "à discuter"); requests may say "willing to pay".
        _default_currency(data)
        if data.get("paid"):
            _check_amount(self, "price", data.get("price"))
            if offer and data.get("price") is None and not data.get("price_negotiable") and "price" not in self.errors:
                self.add_error("price", _("Indiquez un prix ou cochez « Prix à discuter »."))
        else:
            data["price"] = None
            data["price_negotiable"] = False
        return data


class TicketForm(RouteFormMixin, PlainInitialMixin, FutureDateMixin, forms.ModelForm):
    """Plane tickets: sellers give the flight and a price; seekers give a route,
    a date and an optional budget. Never a booking reference."""

    class Meta:
        model = TicketListing
        fields = [
            "kind", "airport", "airport2", "stopover1", "stopover1_flight", "stopover2", "stopover2_flight",
            "date", "time", "flexible_dates", "airline", "flight_number", "cabin", "baggage", "tickets",
            "name_change", "price", "currency", "price_negotiable", "description",
        ]
        labels = {
            "kind": _("Vous cédez ou vous cherchez un billet ?"),
            "airport": _("Aéroport de départ"),
            "airport2": _("Aéroport d'arrivée"),
            "date": _("Date du vol"),
            "time": _("Heure de départ"),
            "flexible_dates": _("Dates flexibles"),
            "airline": _("Compagnie aérienne"),
            "flight_number": _("Numéro du vol"),
            "cabin": _("Classe"),
            "baggage": _("Bagages inclus"),
            "tickets": _("Nombre de billets"),
            "name_change": _("Changement de nom du passager"),
            "price": _("Prix"),
            "currency": _("Devise"),
            "price_negotiable": _("Prix à discuter"),
            "description": _("Informations complémentaires"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("currency", "cabin", "tickets", "stopover1", "stopover2"):
            self.fields[name].required = False

    def clean(self):
        data = super().clean()
        sale = data.get("kind") == TicketListing.SELL
        data["flight_number"] = normalize_flight_numbers(data.get("flight_number"))
        _default_currency(data)
        if not data.get("cabin"):
            data["cabin"] = "economy"
        tickets = data.get("tickets") or 1
        if not 1 <= tickets <= TicketListing.MAX_TICKETS:
            self.add_error("tickets", _("Entre 1 et 9 billets."))
        data["tickets"] = tickets

        if sale:
            if not data.get("time"):
                self.add_error("time", _("Indiquez l'heure de départ."))
            if not (data.get("airline") or "").strip():
                self.add_error("airline", _("Indiquez la compagnie aérienne."))
            if not data.get("flight_number"):
                self.add_error("flight_number", _("Indiquez le numéro du vol."))
            if not data.get("name_change"):
                self.add_error("name_change", _("Indiquez si le nom du passager peut être changé."))
            data["flexible_dates"] = False
            _check_amount(self, "price", data.get("price"))
            if data.get("price") is None and not data.get("price_negotiable") and "price" not in self.errors:
                self.add_error("price", _("Indiquez le prix de revente ou cochez « Prix à discuter »."))
            return self._clean_route(data, keep_flights=True)

        # Looking for a ticket: a route, a date (possibly flexible) and a budget.
        for name in ("airline", "flight_number", "name_change", "baggage"):
            data[name] = ""
        data["time"] = None
        data["stopover1"] = data["stopover2"] = ""
        data["stopover1_flight"] = data["stopover2_flight"] = ""
        _check_amount(self, "price", data.get("price"))
        return self._clean_route(data)
