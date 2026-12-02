import datetime

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Account
from posts.models import ElderlyRequest, PackageRequest, Report, TravelOffer

User = get_user_model()


def make_member(username):
    user = User.objects.create_user(username, f"{username}@example.com", "Voyage-Lyon-2026!")
    Account.objects.create(user=user, tel="0612345678", email_verified_at=timezone.now())
    return user


def in_days(days):
    return timezone.localdate() + datetime.timedelta(days=days)


def offer_data(**overrides):
    data = {
        "date": in_days(10).isoformat(),
        "airport": "Paris CDG",
        "airport2": "Beyrouth",
        "departure": "10:30",
        "poids": "5",
    }
    data.update(overrides)
    return data


def package_data(**overrides):
    data = {
        "request_type": "package",
        "description": "Documents",
        "poids": "2.5",
        "depart": "Lyon",
        "destination": "Casablanca",
        "date": in_days(12).isoformat(),
    }
    data.update(overrides)
    return data


def elderly_data(**overrides):
    data = {
        "request_type": "elderly",
        "flight_date": in_days(9).isoformat(),
        "heure": "14:05",
        "airport": "Paris CDG",
        "airport2": "Beyrouth",
        "flight_number": "ME212",
        "details": "Aide à l'enregistrement.",
    }
    data.update(overrides)
    return data


class PublishingTests(TestCase):

    def setUp(self):
        cache.clear()
        self.member = make_member("camille")
        self.client.force_login(self.member)

    def test_publishing_an_offer_confirms_it_on_the_next_page(self):
        response = self.client.post(reverse("travel"), offer_data(), follow=True)
        self.assertRedirects(response, reverse("demandes"))
        self.assertContains(response, "Votre offre de voyage a été publiée.")
        self.assertEqual(TravelOffer.objects.get().user, self.member)

    def test_offer_rejects_past_dates_bad_weights_and_identical_airports(self):
        cases = [
            offer_data(date=in_days(-1).isoformat()),
            offer_data(poids="0"),
            offer_data(poids="-3"),
            offer_data(poids="150"),
            offer_data(airport2=" paris cdg "),
            offer_data(elder="on", flight_number=""),
        ]
        for data in cases:
            response = self.client.post(reverse("travel"), data)
            self.assertEqual(response.status_code, 200, data)
            self.assertTrue(response.context["form"].errors, data)
        self.assertFalse(TravelOffer.objects.exists())

    def test_package_request_rejects_negative_weight_and_same_cities(self):
        for data in [package_data(poids="-5"), package_data(destination="lyon")]:
            response = self.client.post(reverse("send"), data)
            self.assertTrue(response.context["form"].errors, data)
        self.assertFalse(PackageRequest.objects.exists())

    def test_package_request_keeps_the_chosen_date_after_an_error(self):
        data = package_data(poids="-5")
        response = self.client.post(reverse("send"), data)
        self.assertContains(response, f'value="{data["date"]}"')

    def test_elderly_request_with_a_past_date_is_rejected(self):
        response = self.client.post(reverse("send"), elderly_data(flight_date=in_days(-1).isoformat()))
        self.assertIn("flight_date", response.context["elderly_form"].errors)
        self.assertFalse(ElderlyRequest.objects.exists())

    def test_valid_elderly_request_is_published(self):
        response = self.client.post(reverse("send"), elderly_data(), follow=True)
        self.assertRedirects(response, reverse("demandes"))
        self.assertContains(response, "Votre demande d&#x27;accompagnement a été publiée.")
        self.assertEqual(ElderlyRequest.objects.get().user, self.member)

    def test_error_messages_are_in_french(self):
        response = self.client.post(reverse("travel"), offer_data(date="pas une date"))
        self.assertContains(response, "Saisissez une date valide")


class OwnerJourneyTests(TestCase):
    """Publish, then edit, then delete, as the owner and as someone else."""

    def setUp(self):
        cache.clear()
        self.owner = make_member("owner")
        self.other = make_member("other")

    def test_owner_can_edit_and_delete_an_offer(self):
        self.client.force_login(self.owner)
        self.client.post(reverse("travel"), offer_data())
        offer = TravelOffer.objects.get()

        page = self.client.get(reverse("edit_offer", args=[offer.id]))
        # French formatting must not break the number field (5,0 is invalid there).
        self.assertContains(page, 'value="5.0"')

        response = self.client.post(reverse("edit_offer", args=[offer.id]), offer_data(poids="7.5"), follow=True)
        self.assertRedirects(response, reverse("my_listings"))
        self.assertContains(response, "Votre offre a été modifiée.")
        offer.refresh_from_db()
        self.assertEqual(offer.poids, 7.5)

        response = self.client.post(reverse("delete_offer", args=[offer.id]), follow=True)
        self.assertContains(response, "Votre offre a été supprimée.")
        self.assertFalse(TravelOffer.objects.exists())

    def test_edit_page_of_an_elderly_request_shows_iso_date_and_time(self):
        request = ElderlyRequest.objects.create(
            user=self.owner, flight_date=in_days(9), heure="14:05", airport="CDG", flight_number="ME212"
        )
        self.client.force_login(self.owner)
        page = self.client.get(reverse("edit_elderly_request", args=[request.id]))
        self.assertContains(page, f'value="{in_days(9).isoformat()}"')
        self.assertContains(page, 'value="14:05"')

    def test_editing_an_old_listing_without_changing_its_date_is_allowed(self):
        offer = TravelOffer.objects.create(
            user=self.owner, date=in_days(-3), airport="A", airport2="B", departure="10:00", poids=5
        )
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("edit_offer", args=[offer.id]),
            offer_data(date=in_days(-3).isoformat(), airport="A", airport2="B", poids="6"),
        )
        self.assertRedirects(response, reverse("my_listings"))

    def test_other_members_cannot_touch_someone_elses_listings(self):
        offer = TravelOffer.objects.create(user=self.owner, date=in_days(5), airport="A", airport2="B", departure="10:00", poids=3)
        package = PackageRequest.objects.create(user=self.owner, description="x", poids=1, depart="A", destination="B", date=in_days(5))
        elderly = ElderlyRequest.objects.create(user=self.owner, flight_date=in_days(5), heure="10:00", airport="A", flight_number="X1")

        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse("edit_offer", args=[offer.id])).status_code, 404)
        for name, obj in [
            ("edit_offer", offer), ("delete_offer", offer),
            ("edit_request", package), ("delete_request", package),
            ("edit_elderly_request", elderly), ("delete_elderly_request", elderly),
        ]:
            response = self.client.post(reverse(name, args=[obj.id]), offer_data())
            self.assertEqual(response.status_code, 404, name)

        self.assertTrue(TravelOffer.objects.filter(id=offer.id).exists())
        self.assertTrue(PackageRequest.objects.filter(id=package.id).exists())
        self.assertTrue(ElderlyRequest.objects.filter(id=elderly.id).exists())

    def test_delete_requires_post(self):
        offer = TravelOffer.objects.create(user=self.owner, date=in_days(5), airport="A", airport2="B", departure="10:00", poids=3)
        self.client.force_login(self.owner)
        self.client.get(reverse("delete_offer", args=[offer.id]))
        self.assertTrue(TravelOffer.objects.filter(id=offer.id).exists())

    def test_my_listings_includes_elderly_requests_and_labels_expired_ones(self):
        ElderlyRequest.objects.create(user=self.owner, flight_date=in_days(9), heure="10:00", airport="Nice", flight_number="AF1")
        TravelOffer.objects.create(user=self.owner, date=in_days(-2), airport="Old", airport2="Trip", departure="10:00", poids=3)
        self.client.force_login(self.owner)
        response = self.client.get(reverse("my_listings"))
        self.assertContains(response, "Mes demandes d'accompagnement")
        self.assertContains(response, "Départ de Nice")
        self.assertContains(response, "Expirée")


class ListingPageTests(TestCase):

    def setUp(self):
        cache.clear()
        self.viewer = make_member("viewer")
        self.poster = make_member("poster")
        self.client.force_login(self.viewer)

    def make_offers(self, count, **fields):
        for i in range(count):
            TravelOffer.objects.create(
                user=self.poster,
                date=fields.get("date", in_days(2 + i)),
                airport=fields.get("airport", "Paris CDG"),
                airport2=fields.get("airport2", "Beyrouth"),
                departure="10:00",
                poids=5,
            )

    def test_offers_are_paginated_by_20(self):
        self.make_offers(25)
        first = self.client.get(reverse("offres"))
        self.assertEqual(len(first.context["offers"]), 20)
        self.assertContains(first, "Page 1 sur 2")
        self.assertContains(first, 'rel="next"')

        second = self.client.get(reverse("offres") + "?page=2")
        self.assertEqual(len(second.context["offers"]), 5)
        self.assertContains(second, 'rel="prev"')

    def test_filters_are_kept_when_changing_page(self):
        self.make_offers(22, airport="Lyon")
        response = self.client.get(reverse("offres") + "?origin=Lyon")
        self.assertContains(response, "?origin=Lyon&page=2")

    def test_expired_offers_are_hidden_and_filters_work(self):
        self.make_offers(1, date=in_days(-1), airport="Ancien")
        self.make_offers(1, airport="Lyon", airport2="Tunis")
        self.make_offers(1, airport="Nice", airport2="Alger")

        response = self.client.get(reverse("offres"))
        self.assertNotContains(response, "Ancien")

        response = self.client.get(reverse("offres") + "?origin=lyon")
        # The airport list on the page contains every city, so check the results themselves.
        self.assertEqual([o.airport2 for o in response.context["offers"]], ["Tunis"])

    def test_invalid_filter_date_shows_a_readable_error(self):
        response = self.client.get(reverse("offres") + "?date=demain")
        self.assertContains(response, "Date : Saisissez une date valide.")

    def test_elderly_requests_have_their_own_pagination(self):
        for i in range(23):
            ElderlyRequest.objects.create(user=self.poster, flight_date=in_days(3 + i), heure="10:00", airport="CDG", flight_number=f"AF{i}")
        response = self.client.get(reverse("demandes") + "?epage=2")
        self.assertEqual(len(response.context["elderly_requests"]), 3)
        self.assertEqual(response.context["demandes"].number, 1)

    def test_listing_pages_use_a_fixed_number_of_queries(self):
        self.make_offers(20)
        with CaptureQueriesContext(connection) as small:
            self.client.get(reverse("offres"))
        others = [make_member(f"p{i}") for i in range(10)]
        for member in others:
            TravelOffer.objects.create(user=member, date=in_days(3), airport="A", airport2="B", departure="10:00", poids=5)
        with CaptureQueriesContext(connection) as large:
            self.client.get(reverse("offres"))
        self.assertEqual(len(small.captured_queries), len(large.captured_queries))

    def test_weights_are_displayed_without_trailing_zero(self):
        self.make_offers(1)
        response = self.client.get(reverse("offres"))
        self.assertContains(response, "5 kg")
        self.assertNotContains(response, "5.0 kg")


class ReportTests(TestCase):

    def setUp(self):
        cache.clear()
        self.reporter = make_member("reporter")
        self.poster = make_member("poster")
        self.offer = TravelOffer.objects.create(user=self.poster, date=in_days(5), airport="A", airport2="B", departure="10:00", poids=3)
        self.elderly = ElderlyRequest.objects.create(user=self.poster, flight_date=in_days(5), heure="10:00", airport="CDG", flight_number="X1")
        self.client.force_login(self.reporter)

    def test_report_confirmation_is_shown(self):
        response = self.client.post(reverse("report_offer", args=[self.offer.id]), {"reason": "fraud"}, follow=True)
        self.assertRedirects(response, reverse("offres"))
        self.assertContains(response, "Votre signalement a bien été envoyé")
        self.assertEqual(Report.objects.get().travel_offer, self.offer)

    def test_second_report_on_the_same_listing_is_refused(self):
        self.client.post(reverse("report_offer", args=[self.offer.id]), {"reason": "fraud"})
        response = self.client.get(reverse("report_offer", args=[self.offer.id]), follow=True)
        self.assertContains(response, "Vous avez déjà signalé cette annonce.")
        self.assertEqual(Report.objects.count(), 1)

    def test_missing_reason_explains_and_keeps_the_text(self):
        response = self.client.post(reverse("report_offer", args=[self.offer.id]), {"description": "Prix suspect"})
        self.assertContains(response, "Veuillez sélectionner un motif.")
        self.assertContains(response, "Prix suspect")
        self.assertFalse(Report.objects.exists())

    def test_elderly_requests_can_be_reported(self):
        response = self.client.post(reverse("report_elderly_request", args=[self.elderly.id]), {"reason": "false_information"}, follow=True)
        self.assertRedirects(response, reverse("demandes"))
        self.assertEqual(Report.objects.get().elderly_request, self.elderly)

    def test_own_listing_cannot_be_reported(self):
        self.client.force_login(self.poster)
        response = self.client.post(reverse("report_offer", args=[self.offer.id]), {"reason": "fraud"}, follow=True)
        self.assertContains(response, "Vous ne pouvez pas signaler votre propre annonce.")
        self.assertFalse(Report.objects.exists())
