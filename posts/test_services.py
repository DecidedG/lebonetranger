"""Services: offers and requests for shopping, documents (France), airport, welcome, carpooling, other."""

from decimal import Decimal

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from posts.forms import ServiceForm
from posts.models import Report, ServiceListing
from posts.tests import in_days, make_member


def data(**overrides):
    base = {"kind": "request", "category": "shopping", "title": "Chargeur MacBook",
            "description": "Modèle 67 W, environ 70 €.", "depart": "Paris", "destination": "Beyrouth",
            "date": in_days(10).isoformat()}
    base.update(overrides)
    return base


class ServiceFormTests(TestCase):
    def test_shopping_request_is_valid(self):
        form = ServiceForm(data(paid="on", price="15", item_value="70"))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["item_value"], Decimal("70"))

    def test_description_required_for_some_types_only(self):
        for category in ("shopping", "airport", "welcome"):
            form = ServiceForm(data(category=category, description="", airport_direction="pickup"))
            self.assertIn("description", form.errors, category)
        form = ServiceForm(data(category="other", description="", custom_category="Siège auto"))
        self.assertIn("description", form.errors)
        for category, extra in (("document", {"depart": "Paris", "destination": "Lyon"}),
                                ("carpool", {"seats": "2", "depart": "Paris", "destination": "Lyon"})):
            form = ServiceForm(data(category=category, description="", **extra))
            self.assertTrue(form.is_valid(), (category, form.errors))

    def test_other_needs_a_name(self):
        form = ServiceForm(data(category="other", custom_category=""))
        self.assertIn("custom_category", form.errors)
        form = ServiceForm(data(category="other", custom_category="Siège auto", depart="", destination=""))
        self.assertTrue(form.is_valid(), form.errors)  # places are optional for "Autre"

    def test_documents_stay_in_france(self):
        form = ServiceForm(data(category="document", depart="Paris – Charles-de-Gaulle (CDG)",
                                destination="Beyrouth – Rafic Hariri (BEY)"))
        self.assertIn("destination", form.errors)
        form = ServiceForm(data(category="document", depart="Paris", destination="Lyon"))
        self.assertTrue(form.is_valid(), form.errors)

    def test_carpool_rules(self):
        form = ServiceForm(data(category="carpool", kind="offer", depart="Paris", destination="Lyon"))
        self.assertIn("seats", form.errors)
        self.assertIn("time", form.errors)  # offers need a departure time
        form = ServiceForm(data(category="carpool", kind="request", depart="Paris", destination="Lyon", seats="2"))
        self.assertTrue(form.is_valid(), form.errors)

    def test_airport_needs_one_place_and_a_direction(self):
        form = ServiceForm(data(category="airport", depart="", destination="Lyon"))
        self.assertIn("depart", form.errors)
        self.assertIn("airport_direction", form.errors)
        form = ServiceForm(data(category="airport", depart="Paris – Charles-de-Gaulle (CDG)",
                                destination="Lyon", airport_direction="pickup"))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["destination"], "")  # one place only

    def test_paid_offer_needs_a_price_or_negotiable(self):
        offer = {"kind": "offer", "category": "other", "custom_category": "Siège auto"}
        form = ServiceForm(data(paid="on", **offer))
        self.assertIn("price", form.errors)
        form = ServiceForm(data(paid="on", price_negotiable="on", **offer))
        self.assertTrue(form.is_valid(), form.errors)
        form = ServiceForm(data(kind="request", paid="on"))  # requests: budget optional
        self.assertTrue(form.is_valid(), form.errors)

    def test_fields_of_other_types_are_cleared(self):
        form = ServiceForm(data(category="document", depart="Paris", destination="Lyon", seats="3", item_value="50",
                                airport_direction="pickup"))
        self.assertTrue(form.is_valid(), form.errors)
        cd = form.cleaned_data
        self.assertEqual((cd["seats"], cd["item_value"], cd["airport_direction"]), (None, None, ""))


class ServiceLabelTests(TestCase):
    def test_price_labels(self):
        with translation.override("fr"):
            self.assertEqual(ServiceListing(kind="offer", category="carpool").price_label, "Gratuit (entraide)")
            offer = ServiceListing(kind="offer", category="carpool", paid=True, price=Decimal("15"), currency="EUR")
            self.assertEqual(offer.price_label, "Participation aux frais · 15 €/place")
            req = ServiceListing(kind="request", category="shopping", paid=True)
            self.assertEqual(req.price_label, "Prêt(e) à payer · à discuter")
            self.assertEqual(ServiceListing(kind="request", category="shopping").price_label, "")

    def test_category_label_uses_the_custom_name(self):
        self.assertEqual(ServiceListing(category="other", custom_category="Siège auto").category_label, "Siège auto")


class ServicePageTests(TestCase):
    def setUp(self):
        cache.clear()
        self.me = make_member("me")
        self.other = make_member("karim")
        self.client.force_login(self.me)

    def make(self, user=None, **fields):
        base = {"kind": "request", "category": "shopping", "title": "Chargeur", "description": "x",
                "depart": "Paris", "destination": "Beyrouth", "date": in_days(5)}
        base.update(fields)
        return ServiceListing.objects.create(user=user or self.other, **base)

    def test_publishing(self):
        response = self.client.post(reverse("service_new"), data(kind="offer", category="carpool", depart="Paris",
                                                                  destination="Lyon", seats="3", time="09:00",
                                                                  description="", paid="on", price="15"))
        self.assertRedirects(response, reverse("services"))
        service = ServiceListing.objects.get()
        self.assertEqual((service.user, service.kind, service.seats), (self.me, "offer", 3))

    def test_listing_and_filters(self):
        offer = self.make(kind="offer", category="carpool", seats=2, title="Covoit Paris Lyon",
                          destination="Lyon", description="")
        request = self.make(title="Chargeur MacBook")
        self.make(title="Ancien", date=in_days(-1))
        response = self.client.get(reverse("services"))
        self.assertEqual({s.pk for s in response.context["services"]}, {offer.pk, request.pk})
        self.assertNotContains(response, "Ancien")
        response = self.client.get(reverse("services"), {"kind": "offer"})
        self.assertEqual([s.pk for s in response.context["services"]], [offer.pk])
        response = self.client.get(reverse("services"), {"category": "shopping"})
        self.assertEqual([s.pk for s in response.context["services"]], [request.pk])
        response = self.client.get(reverse("services"), {"destination": "Lyon", "kind": "offer"})
        self.assertEqual([s.pk for s in response.context["services"]], [offer.pk])

    def test_detail_edit_delete(self):
        mine = self.make(user=self.me, title="Mon service")
        response = self.client.get(reverse("announcement_detail", args=["service", mine.pk]))
        self.assertContains(response, "Mon service")
        response = self.client.post(reverse("service_edit", args=[mine.pk]), data(title="Nouveau titre"))
        self.assertRedirects(response, reverse("my_listings"))
        mine.refresh_from_db()
        self.assertEqual(mine.title, "Nouveau titre")
        response = self.client.get(reverse("my_listings"))
        self.assertContains(response, "Nouveau titre")
        self.client.post(reverse("service_delete", args=[mine.pk]))
        self.assertFalse(ServiceListing.objects.filter(pk=mine.pk).exists())

    def test_cannot_edit_someone_elses_service(self):
        theirs = self.make()
        response = self.client.post(reverse("service_edit", args=[theirs.pk]), data(title="Piraté"))
        self.assertEqual(response.status_code, 404)

    def test_reporting_a_service(self):
        theirs = self.make()
        self.client.post(reverse("report_service", args=[theirs.pk]), {"reason": "fraud", "description": "Arnaque"})
        self.assertEqual(Report.objects.get().service_listing, theirs)

    def test_navigation_and_english(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, f'href="{reverse("services")}"')
        self.client.post(reverse("set_language"), {"language": "en", "next": "/"})
        response = self.client.get(reverse("service_new"))
        self.assertContains(response, "Are you offering or looking?")
        self.assertContains(response, "Carpooling")


class ServicePlaceTests(TestCase):
    """Shopping and documents take cities (where to buy / deliver, departure / arrival city), not airports."""

    def setUp(self):
        cache.clear()
        self.client.force_login(make_member("me"))

    def test_form_labels_and_plain_fields(self):
        response = self.client.get(reverse("service_new"))
        for text in ("Où acheter ?", "Où livrer ?", "Ville de départ", "Ville d'arrivée"):
            self.assertContains(response, text)
        self.assertContains(response, 'data-plain-for="shopping document carpool"', count=2)
        self.client.post(reverse("set_language"), {"language": "en", "next": "/"})
        response = self.client.get(reverse("service_new"))
        for text in ("Where to buy?", "Where to deliver?", "Departure city", "Arrival city"):
            self.assertContains(response, text)

    @translation.override("fr")
    def test_matching_error_messages(self):
        form = ServiceForm(data(category="shopping", depart="", destination=""))
        self.assertEqual(form.errors["depart"], ["Indiquez où acheter."])
        self.assertEqual(form.errors["destination"], ["Indiquez où livrer."])
        form = ServiceForm(data(category="document", depart="", destination=""))
        self.assertEqual(form.errors["depart"], ["Indiquez la ville de départ."])
        self.assertEqual(form.errors["destination"], ["Indiquez la ville d'arrivée."])

    def test_cities_are_saved_as_typed(self):
        form = ServiceForm(data(category="shopping", depart="Paris, France", destination="Beyrouth"))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual((form.cleaned_data["depart"], form.cleaned_data["destination"]), ("Paris, France", "Beyrouth"))



class ServiceOfferRuleTests(TestCase):
    """Offers ("Je propose") are only carpooling or "Autre"; "Je cherche" comes first."""

    def setUp(self):
        cache.clear()
        self.client.force_login(make_member("me"))

    @translation.override("fr")
    def test_only_carpool_and_other_can_be_offered(self):
        for category in ("shopping", "document", "airport", "welcome"):
            form = ServiceForm(data(kind="offer", category=category, depart="Paris", destination="Lyon",
                                    airport_direction="pickup"))
            self.assertEqual(form.errors.get("category"), ["Pour une offre, choisissez Covoiturage ou Autre."], category)
        form = ServiceForm(data(kind="offer", category="carpool", depart="Paris", destination="Lyon",
                                seats="2", time="08:00", description=""))
        self.assertTrue(form.is_valid(), form.errors)
        form = ServiceForm(data(kind="offer", category="other", custom_category="Siège auto"))
        self.assertTrue(form.is_valid(), form.errors)

    def test_je_cherche_is_first_and_default(self):
        html = self.client.get(reverse("service_new")).content.decode()
        self.assertLess(html.index('value="request"'), html.index('value="offer"'))
        self.assertIn('name="kind" value="request" checked', html)
        services = self.client.get(reverse("services")).content.decode()
        self.assertLess(services.index("?kind=request"), services.index("?kind=offer"))

    def test_request_only_types_are_marked_and_french_cities_offered(self):
        response = self.client.get(reverse("service_new"))
        self.assertContains(response, 'class="type-choice" data-kinds="request"', count=4)  # shopping, document, airport, welcome
        self.assertContains(response, '<datalist id="fr-cities">')
        self.assertContains(response, '<option value="Paris">')
        self.assertContains(response, '<option value="Saint-Étienne">')
        self.assertContains(response, 'data-cities-for="document carpool"', count=2)
