"""Paid service (prices, budgets, filter), phone country codes and the footer link."""

from decimal import Decimal

from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import translation

from accounts.forms import AccountDetailsForm, RegisterForm
from accounts.phone import build_phone, split_phone
from posts.forms import PackageRequestForm, TravelOfferForm
from posts.models import PackageRequest, TravelOffer
from posts.pricing import format_money
from posts.tests import in_days, make_member, offer_data, package_data


class PriceFormTests(TestCase):
    def test_free_by_default(self):
        form = TravelOfferForm(offer_data())
        self.assertTrue(form.is_valid(), form.errors)
        offer = form.save(commit=False)
        self.assertEqual((offer.price_mode, offer.price, offer.currency), ("free", None, "EUR"))

    def test_paid_per_kg(self):
        form = TravelOfferForm(offer_data(price_kind="paid", price_unit="per_kg", price="10", currency="CAD"))
        self.assertTrue(form.is_valid(), form.errors)
        offer = form.save(commit=False)
        self.assertEqual((offer.price_mode, offer.price, offer.currency), ("per_kg", Decimal("10"), "CAD"))

    def test_paid_needs_a_price_or_negotiable(self):
        form = TravelOfferForm(offer_data(price_kind="paid"))
        self.assertIn("price", form.errors)
        form = TravelOfferForm(offer_data(price_kind="paid", price_negotiable="on"))
        self.assertTrue(form.is_valid(), form.errors)

    def test_amount_limits(self):
        form = TravelOfferForm(offer_data(price_kind="paid", price="0"))
        self.assertIn("price", form.errors)
        form = PackageRequestForm(package_data(willing_to_pay="on", budget="200000"))
        self.assertIn("budget", form.errors)

    def test_switching_back_to_free_clears_the_price(self):
        form = TravelOfferForm(offer_data(price_kind="free", price="10", price_negotiable="on"))
        self.assertTrue(form.is_valid(), form.errors)
        offer = form.save(commit=False)
        self.assertEqual((offer.price_mode, offer.price, offer.price_negotiable), ("free", None, False))

    def test_budget_only_when_willing_to_pay(self):
        form = PackageRequestForm(package_data(budget="30"))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertIsNone(form.cleaned_data["budget"])
        form = PackageRequestForm(package_data(willing_to_pay="on", budget_negotiable="on"))
        self.assertTrue(form.is_valid(), form.errors)

    def test_editing_keeps_the_price_choice(self):
        user = make_member("karim")
        offer = TravelOffer.objects.create(user=user, date=in_days(5), airport="Paris", airport2="Beyrouth",
                                           departure="10:00", poids=5, price_mode="flat", price=Decimal("25"))
        form = TravelOfferForm(instance=offer)
        self.assertEqual((form["price_kind"].value(), form["price_unit"].value()), ("paid", "flat"))


class PriceLabelTests(TestCase):
    def offer(self, **kw):
        return TravelOffer(price_mode=kw.pop("mode", "per_kg"), currency=kw.pop("currency", "EUR"), **kw)

    def test_labels_in_french(self):
        with translation.override("fr"):
            self.assertEqual(self.offer(mode="free").price_label, "Gratuit")
            self.assertEqual(self.offer(price=Decimal("10")).price_label, "10 €/kg")
            self.assertEqual(self.offer(mode="flat", price=Decimal("12.5")).price_label, "Forfait 12,50 €")
            self.assertEqual(self.offer(price=Decimal("10"), price_negotiable=True).price_label, "10 €/kg · à discuter")
            self.assertEqual(self.offer(price_negotiable=True).price_label, "Prix à discuter")
            req = PackageRequest(willing_to_pay=True, budget=Decimal("30"), currency="USD")
            self.assertEqual(req.budget_label, "Prêt(e) à payer · 30 $")
            self.assertEqual(PackageRequest(willing_to_pay=False).budget_label, "")

    def test_money_in_english(self):
        with translation.override("en"):
            self.assertEqual(format_money(Decimal("10"), "GBP"), "£10")
            self.assertEqual(format_money(Decimal("10"), "CHF"), "CHF 10")


class PricePageTests(TestCase):
    def setUp(self):
        cache.clear()
        self.me = make_member("me")
        self.client.force_login(self.me)
        other = make_member("karim")
        self.free = TravelOffer.objects.create(user=other, date=in_days(5), airport="Paris", airport2="Beyrouth",
                                               departure="10:00", poids=5)
        self.paid = TravelOffer.objects.create(user=other, date=in_days(6), airport="Paris", airport2="Beyrouth",
                                               departure="10:00", poids=5, price_mode="per_kg", price=Decimal("8"))
        PackageRequest.objects.create(user=other, description="Livres", poids=2, depart="Lyon",
                                      destination="Beyrouth", date=in_days(9), willing_to_pay=True,
                                      budget=Decimal("30"))

    def test_cards_show_prices(self):
        response = self.client.get(reverse("offres"))
        self.assertContains(response, "8 €/kg")
        self.assertContains(response, ">Gratuit</span>")
        response = self.client.get(reverse("demandes"))
        self.assertContains(response, "Prêt(e) à payer · 30 €")

    def test_price_filter(self):
        response = self.client.get(reverse("offres"), {"price": "paid"})
        self.assertEqual([o.pk for o in response.context["offers"]], [self.paid.pk])
        response = self.client.get(reverse("offres"), {"price": "free"})
        self.assertEqual([o.pk for o in response.context["offers"]], [self.free.pk])
        response = self.client.get(reverse("demandes"), {"price": "free"})
        self.assertEqual(len(response.context["demandes"]), 0)

    def test_alert_email_mentions_the_price(self):
        PackageRequest.objects.create(user=self.me, description="Docs", poids=1, depart="Paris",
                                      destination="Beyrouth", date=in_days(20))
        other = make_member("rita")
        self.client.force_login(other)
        self.client.post(reverse("travel"), offer_data(airport="Paris", airport2="Beyrouth", price_kind="paid",
                                                       price="5", price_unit="flat"))
        self.assertTrue(any("Forfait 5" in m.body for m in mail.outbox), [m.body for m in mail.outbox])


class PhoneTests(TestCase):
    def test_building_numbers(self):
        self.assertEqual(build_phone("LB", "", "03 123 456"), "+961 3123456")
        self.assertEqual(build_phone("FR", "", "06 12 34 56 78"), "+33 612345678")
        self.assertEqual(build_phone("IT", "", "06 1234 5678"), "+39 0612345678")  # Italy keeps its 0
        self.assertEqual(build_phone("OTHER", "+380", "50 123 4567"), "+380 501234567")
        self.assertEqual(build_phone("FR", "", "+961 3 123 456"), "+961 3123456")  # a typed code wins
        self.assertEqual(build_phone("", "", "0033 6 12 34 56 78"), "+33 612345678")
        self.assertIsNone(build_phone("FR", "", "12"))
        self.assertIsNone(build_phone("OTHER", "abc", "123456"))

    def test_splitting_for_the_form(self):
        self.assertEqual(split_phone("+961 3123456"), ("LB", "3123456"))
        self.assertEqual(split_phone("+33 6 12 34 56 78"), ("FR", "6 12 34 56 78"))
        self.assertEqual(split_phone("0612345678"), ("", "0612345678"))

    def registration(self, **overrides):
        data = {"fname": "Rita", "lname": "Khoury", "username": "rita", "email": "rita@example.com",
                "dial": "LB", "number": "03 123 456", "password": "Voyage-Lyon-2026!"}
        data.update(overrides)
        return RegisterForm(data)

    def test_registration_needs_a_country_code(self):
        form = self.registration(dial="")
        self.assertIn("dial", form.errors)
        form = self.registration()
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["number"], "+961 3123456")

    def test_other_code_must_be_typed(self):
        form = self.registration(dial="OTHER")
        self.assertIn("dial_other", form.errors)

    def test_account_page_prefills_the_code(self):
        user = make_member("karim")
        user.account.tel = "+961 3123456"
        user.account.save()
        self.client.force_login(user)
        response = self.client.get(reverse("account"))
        self.assertContains(response, '<option value="LB" selected>')
        self.assertContains(response, 'value="3123456"')
        form = AccountDetailsForm({"first_name": "K", "last_name": "H", "dial": "CA", "tel": "514 555 0199"})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["tel"], "+1 5145550199")


class FooterTests(TestCase):
    def test_instagram_link_on_every_page(self):
        response = self.client.get(reverse("login"))
        self.assertContains(response, 'href="https://www.instagram.com/lebonetranger/"')

    @override_settings(INSTAGRAM_URL="")
    def test_hidden_when_not_set(self):
        response = self.client.get(reverse("login"))
        self.assertNotContains(response, "instagram.com")
