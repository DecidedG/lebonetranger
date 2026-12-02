"""Layovers (escales), connecting flights, arrival airport and partial help."""

import importlib

from django.apps import apps

from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from posts.forms import ElderlyRequestForm, TravelOfferForm, normalize_flight_numbers
from posts.models import ElderlyRequest, TravelOffer
from posts.routes import covers
from posts.tests import elderly_data, in_days, make_member, offer_data

CDG = "Paris – Charles-de-Gaulle (CDG)"
IST = "Istanbul – Aéroport (IST)"
BEY = "Beyrouth – Rafic Hariri (BEY)"
YUL = "Montréal – Trudeau (YUL)"


def trip(user, **fields):
    data = {"date": in_days(10), "airport": CDG, "airport2": BEY, "departure": "10:30", "poids": 5}
    data.update(fields)
    return TravelOffer.objects.create(user=user, **data)


def accompaniment(user, **fields):
    data = {"flight_date": in_days(10), "heure": "08:00", "airport": YUL, "airport2": BEY,
            "stopover1": CDG, "flight_number": "AC870", "stopover1_flight": "ME212", "partial_ok": True}
    data.update(fields)
    return ElderlyRequest.objects.create(user=user, **data)


class FormTests(TestCase):
    def test_flight_numbers_are_tidied(self):
        self.assertEqual(normalize_flight_numbers(" ac 870 ; me212/ "), "AC870, ME212")
        self.assertEqual(normalize_flight_numbers("me212"), "ME212")

    def test_a_lone_second_layover_becomes_the_first(self):
        form = TravelOfferForm(offer_data(stopover2=IST))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual((form.cleaned_data["stopover1"], form.cleaned_data["stopover2"]), (IST, ""))

    def test_layover_cannot_be_departure_arrival_or_twice_the_same(self):
        form = TravelOfferForm(offer_data(airport=CDG, airport2=BEY, stopover1=CDG))
        self.assertIn("stopover1", form.errors)
        form = TravelOfferForm(offer_data(airport=CDG, airport2=BEY, stopover1=IST, stopover2=IST))
        self.assertIn("stopover2", form.errors)

    def test_lone_second_layover_moves_up_with_its_flight(self):
        form = ElderlyRequestForm(elderly_data(stopover2=IST, stopover2_flight="tk 826"))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual((form.cleaned_data["stopover1"], form.cleaned_data["stopover1_flight"]), (IST, "TK826"))
        self.assertEqual((form.cleaned_data["stopover2"], form.cleaned_data["stopover2_flight"]), ("", ""))

    def test_accompaniment_needs_the_connecting_flight(self):
        form = ElderlyRequestForm(elderly_data(stopover1=IST))
        self.assertIn("stopover1_flight", form.errors)

    def test_trip_needs_connecting_flight_only_when_accompanying(self):
        form = TravelOfferForm(offer_data(stopover1=IST, stopover1_flight="TK826"))  # parcels only
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["stopover1_flight"], "")
        form = TravelOfferForm(offer_data(stopover1=IST, elder="on", flight_number="TK1830"))
        self.assertIn("stopover1_flight", form.errors)

    def test_both_layovers_wrong_does_not_crash(self):
        form = TravelOfferForm(offer_data(airport=CDG, airport2=BEY, stopover1=CDG, stopover2=BEY))
        self.assertIn("stopover1", form.errors)
        self.assertIn("stopover2", form.errors)

    def test_accompaniment_needs_an_arrival(self):
        form = ElderlyRequestForm(elderly_data(airport2=""))
        self.assertIn("airport2", form.errors)

    def test_partial_help_is_kept_only_with_layovers(self):
        form = ElderlyRequestForm(elderly_data(stopover1=IST, stopover1_flight="TK826"))  # checkbox left unticked
        self.assertTrue(form.is_valid(), form.errors)
        self.assertFalse(form.cleaned_data["partial_ok"])
        form = ElderlyRequestForm(elderly_data())  # direct flight
        self.assertTrue(form.is_valid(), form.errors)
        self.assertTrue(form.cleaned_data["partial_ok"])


class RouteRuleTests(TestCase):
    def test_whole_route_and_any_leg(self):
        points = [YUL, CDG, BEY]
        self.assertTrue(covers(points, "Montréal", "Beyrouth"))
        self.assertFalse(covers(points, "Paris", "Beyrouth"))
        self.assertTrue(covers(points, "Paris", "Beyrouth", whole_route=False))
        self.assertTrue(covers(points, "Montréal", "Paris", whole_route=False))
        self.assertFalse(covers(points, "Beyrouth", "Paris", whole_route=False))
        self.assertFalse(covers(points, "", "Montréal", whole_route=False))


class PagesTests(TestCase):
    def setUp(self):
        cache.clear()
        self.me = make_member("me")
        self.traveller = make_member("karim")
        self.family = make_member("rita")
        self.client.force_login(self.me)

    def test_publishing_a_trip_with_a_layover(self):
        response = self.client.post(reverse("travel"), offer_data(airport=CDG, airport2=BEY, stopover1=IST,
                                                                  stopover1_flight="tk826",
                                                                  elder="on", flight_number="tk1830"))
        self.assertEqual(response.status_code, 302)
        offer = TravelOffer.objects.get()
        self.assertEqual(offer.route_points, [CDG, IST, BEY])
        self.assertEqual((offer.flight_number, offer.stopover1_flight), ("TK1830", "TK826"))
        self.assertEqual(offer.flights_display, "TK1830, TK826")

    def test_cards_show_the_layover(self):
        trip(self.traveller, stopover1=IST)
        response = self.client.get(reverse("offres"))
        self.assertContains(response, '<span class="route-stop"', count=1)
        self.assertContains(response, ">IST</span>")
        self.assertContains(response, "1 escale")

    def test_travellers_search_parcels_vs_accompaniment(self):
        trip(self.traveller, stopover1=IST)                     # parcels only
        helper = trip(self.family, stopover1=IST, elder=True, flight_number="TK1830", stopover1_flight="TK826")
        response = self.client.get(reverse("offres"), {"origin": "Istanbul", "destination": "Beyrouth"})
        self.assertEqual([o.pk for o in response.context["offers"]], [helper.pk])
        response = self.client.get(reverse("offres"), {"origin": "Paris", "destination": "Beyrouth"})
        self.assertEqual(len(response.context["offers"]), 2)

    def test_requests_search_finds_a_shared_leg(self):
        partial = accompaniment(self.family)
        whole = accompaniment(self.traveller, partial_ok=False)
        response = self.client.get(reverse("demandes"), {"origin": "Paris", "destination": "Beyrouth"})
        self.assertEqual([r.pk for r in response.context["elderly_requests"]], [partial.pk])
        response = self.client.get(reverse("demandes"), {"origin": "Montréal", "destination": "Beyrouth"})
        self.assertEqual(len(response.context["elderly_requests"]), 2)

    def test_old_requests_without_arrival_still_display(self):
        accompaniment(self.family, airport2="", stopover1="")
        response = self.client.get(reverse("demandes"))
        self.assertContains(response, "Départ de")

    def test_cards_list_every_flight(self):
        accompaniment(self.family)
        response = self.client.get(reverse("demandes"))
        self.assertContains(response, "AC870, ME212")

    def test_old_comma_lists_are_split_by_the_migration(self):
        old = accompaniment(self.family, flight_number="AC870, ME212", stopover1_flight="")
        direct = trip(self.traveller, elder=True, flight_number="ME212, ME213")  # no layover: left alone
        migration = importlib.import_module("posts.migrations.0008_connecting_flights")
        migration.split_flight_lists(apps, None)
        old.refresh_from_db()
        direct.refresh_from_db()
        self.assertEqual((old.flight_number, old.stopover1_flight), ("AC870", "ME212"))
        self.assertEqual(direct.flight_number, "ME212, ME213")

    def test_edit_form_shows_saved_layovers(self):
        mine = trip(self.me, stopover1=IST)
        response = self.client.get(reverse("edit_offer", args=[mine.pk]))
        self.assertContains(response, f'value="{IST}"')
        self.assertContains(response, 'id="stopover2"')


class AccompanimentAlertTests(TestCase):
    def setUp(self):
        cache.clear()
        self.traveller = make_member("karim")
        self.parcel_only = make_member("georges")
        self.family = make_member("rita")

    def publish_request(self, **overrides):
        self.client.force_login(self.family)
        data = elderly_data(airport=YUL, airport2=BEY, stopover1=CDG, flight_number="AC870", stopover1_flight="ME212",
                            flight_date=in_days(10).isoformat(), partial_ok="on")
        data.update(overrides)
        return self.client.post(reverse("send"), data)

    def test_request_alerts_a_traveller_on_a_shared_leg(self):
        trip(self.traveller, elder=True, flight_number="ME212")
        trip(self.parcel_only)  # same leg, but no accompaniment offered
        self.publish_request()
        self.assertEqual([m.to for m in mail.outbox], [[self.traveller.email]])
        self.assertIn("accompagnateur", mail.outbox[0].subject)

    def test_whole_journey_only_skips_partial_trips(self):
        trip(self.traveller, elder=True, flight_number="XX1")
        self.publish_request(partial_ok="")
        self.assertEqual(mail.outbox, [])

    def test_same_flight_number_matches_even_with_other_spellings(self):
        trip(self.traveller, elder=True, airport="CDG Roissy", airport2="BEY", flight_number="me 212")
        self.publish_request(partial_ok="")
        self.assertEqual(len(mail.outbox), 1)

    def test_new_trip_alerts_the_family(self):
        accompaniment(self.family)
        self.client.force_login(self.traveller)
        self.client.post(reverse("travel"), offer_data(airport=CDG, airport2=BEY, date=in_days(10).isoformat(),
                                                       elder="on", flight_number="ME212"))
        self.assertEqual([m.to for m in mail.outbox], [[self.family.email]])

    def test_far_away_dates_do_not_match(self):
        trip(self.traveller, elder=True, flight_number="ME212", date=in_days(14))
        self.publish_request()
        self.assertEqual(mail.outbox, [])


class AirportListTests(TestCase):
    def test_mena_turkey_and_cyprus_airports_are_offered(self):
        from posts.airports import airport_choices
        codes = {a["code"] for a in airport_choices()}
        for code in ("AMM", "AQJ", "CAI", "SPX", "HBE", "AUH", "SHJ", "DWC", "DMM", "BGW", "EBL",
                     "DAM", "CMN", "ALG", "TUN", "ESB", "AYT", "PFO"):
            self.assertIn(code, codes)

    def test_searching_by_city_finds_every_airport_of_that_city(self):
        user = make_member("karim")
        trip(user, airport="Le Caire – Sphinx (SPX)", airport2=BEY)
        trip(user, airport="Le Caire (CAI)", airport2=BEY)
        self.client.force_login(make_member("me"))
        response = self.client.get(reverse("offres"), {"origin": "Le Caire (CAI)"})
        self.assertEqual(len(response.context["offers"]), 2)

    def test_layover_can_be_typed_when_missing_from_the_list(self):
        self.client.force_login(make_member("me"))
        response = self.client.get(reverse("send") + "?type=elderly")
        self.assertContains(response, "Escale pas dans la liste ?")
        form = ElderlyRequestForm(elderly_data(stopover1="Sohag, Égypte", stopover1_flight="MS101"))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["stopover1"], "Sohag, Égypte")
