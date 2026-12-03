"""Flight tickets: passed on (with the name-change answer) or looked for. No booking reference."""

from decimal import Decimal

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from posts.forms import TicketForm
from posts.models import Report, TicketListing
from posts.tests import in_days, make_member

CDG = "Paris – Charles-de-Gaulle (CDG)"
BEY = "Beyrouth – Rafic Hariri (BEY)"
IST = "Istanbul – Aéroport (IST)"


def sale(**overrides):
    base = {"kind": "sell", "airport": CDG, "airport2": BEY, "date": in_days(20).isoformat(), "time": "09:40",
            "airline": "Middle East Airlines", "flight_number": "me212", "cabin": "economy", "tickets": "1",
            "name_change": "confirmed", "price": "250", "currency": "EUR"}
    base.update(overrides)
    return base


class TicketFormTests(TestCase):
    def test_a_complete_sale_is_valid(self):
        form = TicketForm(sale(stopover1=IST, stopover1_flight="tk826"))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["flight_number"], "ME212")
        self.assertEqual(form.cleaned_data["stopover1_flight"], "TK826")  # kept, but optional

    def test_a_sale_needs_flight_details_name_change_and_price(self):
        form = TicketForm(sale(time="", airline="", flight_number="", name_change="", price=""))
        for field in ("time", "airline", "flight_number", "name_change", "price"):
            self.assertIn(field, form.errors, field)
        form = TicketForm(sale(price="", price_negotiable="on"))
        self.assertTrue(form.is_valid(), form.errors)

    def test_looking_for_a_ticket_needs_little(self):
        form = TicketForm({"kind": "seek", "airport": CDG, "airport2": BEY, "date": in_days(30).isoformat(),
                           "flexible_dates": "on", "airline": "AF", "stopover1": IST})
        self.assertTrue(form.is_valid(), form.errors)
        cd = form.cleaned_data
        self.assertEqual((cd["airline"], cd["stopover1"], cd["tickets"], cd["price"]), ("", "", 1, None))

    def test_ticket_count_and_route_checks(self):
        self.assertIn("tickets", TicketForm(sale(tickets="12")).errors)
        self.assertIn("airport2", TicketForm(sale(airport2=CDG)).errors)

    def test_the_form_never_asks_for_a_booking_reference(self):
        fields = " ".join(TicketForm().fields).lower()
        for word in ("pnr", "booking", "reference", "reservation"):
            self.assertNotIn(word, fields)


class TicketLabelTests(TestCase):
    def test_price_labels(self):
        with translation.override("fr"):
            self.assertEqual(TicketListing(kind="sell", price=Decimal("250"), currency="EUR").price_label, "250 €")
            self.assertEqual(TicketListing(kind="sell").price_label, "à discuter")
            self.assertEqual(TicketListing(kind="seek", price=Decimal("300"), currency="EUR").price_label,
                             "Budget max. 300 €")
            self.assertEqual(TicketListing(kind="seek").price_label, "")


class TicketPageTests(TestCase):
    def setUp(self):
        cache.clear()
        self.me = make_member("me")
        self.other = make_member("karim")
        self.client.force_login(self.me)

    def make(self, user=None, **fields):
        base = {"kind": "sell", "airport": CDG, "airport2": BEY, "date": in_days(15), "time": "09:40",
                "airline": "MEA", "flight_number": "ME212", "name_change": "confirmed", "price": Decimal("250")}
        base.update(fields)
        return TicketListing.objects.create(user=user or self.other, **base)

    def test_publishing(self):
        response = self.client.post(reverse("ticket_new"), sale())
        self.assertRedirects(response, reverse("tickets"))
        ticket = TicketListing.objects.get()
        self.assertEqual((ticket.user, ticket.flight_number, ticket.name_change), (self.me, "ME212", "confirmed"))

    def test_listing_filters_and_safety_note(self):
        selling = self.make()
        looking = self.make(kind="seek", airport="Lyon – Saint-Exupéry (LYS)", time=None, airline="",
                            flight_number="", name_change="", price=None)
        self.make(date=in_days(-1))
        response = self.client.get(reverse("tickets"))
        self.assertEqual({t.pk for t in response.context["tickets"]}, {selling.pk, looking.pk})
        self.assertContains(response, "Avant de payer un billet")
        self.assertContains(response, "Changement de nom confirmé par la compagnie")
        response = self.client.get(reverse("tickets"), {"kind": "seek"})
        self.assertEqual([t.pk for t in response.context["tickets"]], [looking.pk])
        response = self.client.get(reverse("tickets"), {"origin": "Lyon"})
        self.assertEqual([t.pk for t in response.context["tickets"]], [looking.pk])

    def test_detail_edit_delete_report(self):
        mine = self.make(user=self.me)
        response = self.client.get(reverse("announcement_detail", args=["ticket", mine.pk]))
        self.assertContains(response, "ME212")
        self.client.post(reverse("ticket_edit", args=[mine.pk]), sale(price="200"))
        mine.refresh_from_db()
        self.assertEqual(mine.price, Decimal("200"))
        self.assertContains(self.client.get(reverse("my_listings")), "Mes billets")
        self.client.post(reverse("ticket_delete", args=[mine.pk]))
        self.assertFalse(TicketListing.objects.filter(pk=mine.pk).exists())

        theirs = self.make()
        self.client.post(reverse("report_ticket", args=[theirs.pk]), {"reason": "fraud", "description": "Faux billet"})
        self.assertEqual(Report.objects.get().ticket_listing, theirs)

    def test_navigation_and_english(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, f'href="{reverse("tickets")}"')
        self.client.post(reverse("set_language"), {"language": "en", "next": "/"})
        response = self.client.get(reverse("tickets"))
        self.assertContains(response, "<h1>Flight tickets</h1>", html=True)
        self.assertContains(self.client.get(reverse("ticket_new")), "Passenger name change")
