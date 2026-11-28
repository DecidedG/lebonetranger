"""Tests for the November 2026 additions: notes, route alerts, message e-mails,
Mon compte and the French / English switch."""

from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from accounts.models import Account
from messaging.models import Conversation, Message
from posts.alerts import city_key, same_route
from posts.models import PackageRequest, RouteAlert, TravelOffer
from posts.tests import in_days, make_member


def trip(**overrides):
    data = {
        "date": in_days(10).isoformat(),
        "airport": "Paris – Charles-de-Gaulle (CDG)",
        "airport2": "Beyrouth – Rafic Hariri (BEY)",
        "departure": "10:30",
        "poids": "5",
    }
    data.update(overrides)
    return data


def package(**overrides):
    data = {
        "request_type": "package",
        "description": "Documents",
        "poids": "1",
        "depart": "Paris – Orly (ORY)",
        "destination": "Beyrouth",
        "date": in_days(20).isoformat(),
    }
    data.update(overrides)
    return data


class NotesTests(TestCase):

    def setUp(self):
        cache.clear()
        self.member = make_member("noor")
        self.client.force_login(self.member)

    def test_notes_are_optional(self):
        self.client.post(reverse("travel"), trip())
        self.assertEqual(TravelOffer.objects.get().notes, "")

    def test_trip_notes_are_saved_and_shown(self):
        self.client.post(reverse("travel"), trip(notes="Pas de liquides, merci."))
        self.assertEqual(TravelOffer.objects.get().notes, "Pas de liquides, merci.")
        self.assertContains(self.client.get(reverse("offres")), "Pas de liquides, merci.")

    def test_package_notes_are_saved_and_shown(self):
        self.client.post(reverse("send"), package(notes="Fragile : verre."))
        self.assertEqual(PackageRequest.objects.get().notes, "Fragile : verre.")
        self.assertContains(self.client.get(reverse("demandes")), "Fragile : verre.")

    def test_notes_are_limited_to_500_characters(self):
        response = self.client.post(reverse("travel"), trip(notes="x" * 501))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(TravelOffer.objects.exists())


class RouteMatchingTests(TestCase):

    def test_airports_from_the_picker_match_their_city(self):
        self.assertEqual(city_key("Paris – Orly (ORY)"), "paris")
        self.assertEqual(city_key("Aéroport de Beyrouth"), "beyrouth")
        self.assertTrue(same_route("Paris – Charles-de-Gaulle (CDG)", "Beyrouth – Rafic Hariri (BEY)",
                                   "Paris", "beyrouth"))
        self.assertFalse(same_route("Paris", "Beyrouth", "Lyon", "Beyrouth"))


class AlertTests(TestCase):

    def setUp(self):
        cache.clear()
        self.traveller = make_member("traveller")
        self.sender = make_member("sender")
        self.watcher = make_member("watcher")

    def test_a_new_trip_emails_the_people_waiting_on_that_route(self):
        PackageRequest.objects.create(user=self.sender, description="Livres", poids=2,
                                      depart="Paris", destination="Beyrouth", date=in_days(20))
        RouteAlert.objects.create(user=self.watcher, depart="Paris", destination="Beyrouth",
                                  want=RouteAlert.WANT_TRIPS)
        self.client.force_login(self.traveller)

        response = self.client.post(reverse("travel"), trip(), follow=True)

        recipients = sorted(m.to[0] for m in mail.outbox)
        self.assertEqual(recipients, ["sender@example.com", "watcher@example.com"])
        self.assertContains(response, "2 personnes sur ce trajet ont été prévenues par e-mail.")
        self.assertIsNotNone(RouteAlert.objects.get().last_sent_at)

    def test_no_email_to_the_poster_or_to_members_who_turned_alerts_off(self):
        Account.objects.filter(user=self.watcher).update(notify_alerts=False)
        RouteAlert.objects.create(user=self.watcher, depart="Paris", destination="Beyrouth",
                                  want=RouteAlert.WANT_TRIPS)
        RouteAlert.objects.create(user=self.traveller, depart="Paris", destination="Beyrouth",
                                  want=RouteAlert.WANT_TRIPS)
        self.client.force_login(self.traveller)
        self.client.post(reverse("travel"), trip())
        self.assertEqual(mail.outbox, [])

    def test_a_new_request_emails_travellers_leaving_before_the_deadline(self):
        TravelOffer.objects.create(user=self.traveller, date=in_days(5), airport="Paris – Orly (ORY)",
                                   airport2="Beyrouth", departure="09:00", poids=8)
        TravelOffer.objects.create(user=self.watcher, date=in_days(40), airport="Paris",
                                   airport2="Beyrouth", departure="09:00", poids=8)
        self.client.force_login(self.sender)
        self.client.post(reverse("send"), package())
        self.assertEqual([m.to[0] for m in mail.outbox], ["traveller@example.com"])

    def test_alert_emails_use_the_recipients_language(self):
        Account.objects.filter(user=self.watcher).update(language="en")
        RouteAlert.objects.create(user=self.watcher, depart="Paris", destination="Beyrouth",
                                  want=RouteAlert.WANT_TRIPS)
        self.client.force_login(self.traveller)
        self.client.post(reverse("travel"), trip())
        self.assertIn("A traveller is making your trip", mail.outbox[0].subject)

    def test_create_and_delete_an_alert(self):
        self.client.force_login(self.watcher)
        self.client.post(reverse("create_alert"), {"origin": "Lyon", "destination": "Beyrouth", "want": "trips"})
        self.client.post(reverse("create_alert"), {"origin": "lyon", "destination": "beyrouth", "want": "trips"})
        self.assertEqual(RouteAlert.objects.count(), 1)

        page = self.client.get(reverse("offres"), {"origin": "Lyon", "destination": "Beyrouth"})
        self.assertTrue(page.context["has_alert"])

        alert = RouteAlert.objects.get()
        self.client.post(reverse("delete_alert", args=[alert.id]))
        self.assertFalse(RouteAlert.objects.exists())

    def test_alerts_are_capped(self):
        for i in range(RouteAlert.MAX_PER_USER):
            RouteAlert.objects.create(user=self.watcher, depart=f"A{i}", destination="B", want="trips")
        self.client.force_login(self.watcher)
        self.client.post(reverse("create_alert"), {"origin": "Z", "destination": "B", "want": "trips"})
        self.assertEqual(RouteAlert.objects.count(), RouteAlert.MAX_PER_USER)

    def test_someone_else_cannot_delete_my_alert(self):
        alert = RouteAlert.objects.create(user=self.watcher, depart="A", destination="B", want="trips")
        self.client.force_login(self.sender)
        self.assertEqual(self.client.post(reverse("delete_alert", args=[alert.id])).status_code, 404)


class MessageEmailTests(TestCase):

    def setUp(self):
        cache.clear()
        self.alice = make_member("alice")
        self.bob = make_member("bob")
        self.client.force_login(self.alice)

    def test_only_the_first_unread_message_sends_an_email(self):
        self.client.post(reverse("start_conversation", args=[self.bob.id]), {"content": "Bonjour !"})
        conversation = Conversation.objects.get()
        self.client.post(reverse("chat", args=[conversation.id]), {"content": "Vous êtes là ?"})
        self.assertEqual([m.to[0] for m in mail.outbox], ["bob@example.com"])
        self.assertIn("Bonjour !", mail.outbox[0].body)

    def test_reading_the_conversation_rearms_the_email(self):
        self.client.post(reverse("start_conversation", args=[self.bob.id]), {"content": "Un"})
        conversation = Conversation.objects.get()
        self.client.force_login(self.bob)
        self.client.get(reverse("chat", args=[conversation.id]))
        self.client.force_login(self.alice)
        self.client.post(reverse("chat", args=[conversation.id]), {"content": "Deux"})
        self.assertEqual(len(mail.outbox), 2)

    def test_members_can_turn_message_emails_off(self):
        Account.objects.filter(user=self.bob).update(notify_messages=False)
        self.client.post(reverse("start_conversation", args=[self.bob.id]), {"content": "Bonjour"})
        self.assertEqual(Message.objects.count(), 1)
        self.assertEqual(mail.outbox, [])


class AccountPageTests(TestCase):

    def setUp(self):
        cache.clear()
        self.member = make_member("karim")
        self.client.force_login(self.member)

    def test_update_details(self):
        response = self.client.post(reverse("account"), {
            "section": "details", "first_name": "Karim", "last_name": "Haddad", "tel": "+33 6 11 22 33 44",
        })
        self.assertRedirects(response, reverse("account"))
        self.member.refresh_from_db()
        self.assertEqual(self.member.get_full_name(), "Karim Haddad")
        self.assertEqual(self.member.account.tel, "+33 6 11 22 33 44")

    def test_invalid_phone_is_refused(self):
        response = self.client.post(reverse("account"), {
            "section": "details", "first_name": "Karim", "last_name": "H", "tel": "abc",
        })
        self.assertEqual(response.status_code, 400)

    def test_email_preferences(self):
        self.client.post(reverse("account"), {"section": "emails", "notify_alerts": "on"})
        account = Account.objects.get(user=self.member)
        self.assertFalse(account.notify_messages)
        self.assertTrue(account.notify_alerts)

    def test_change_password_keeps_the_member_logged_in(self):
        self.client.post(reverse("account"), {
            "section": "password", "old_password": "Voyage-Lyon-2026!",
            "new_password1": "Cedre-Beyrouth-77!", "new_password2": "Cedre-Beyrouth-77!",
        })
        self.member.refresh_from_db()
        self.assertTrue(self.member.check_password("Cedre-Beyrouth-77!"))
        self.assertEqual(self.client.get(reverse("account")).status_code, 200)

    def test_delete_needs_the_password_and_the_box(self):
        self.client.post(reverse("account"), {"section": "delete", "password": "wrong", "confirm": "on"})
        self.client.post(reverse("account"), {"section": "delete", "password": "Voyage-Lyon-2026!"})
        self.assertTrue(type(self.member).objects.filter(pk=self.member.pk).exists())

        self.client.post(reverse("account"), {"section": "delete", "password": "Voyage-Lyon-2026!", "confirm": "on"})
        self.assertFalse(type(self.member).objects.filter(pk=self.member.pk).exists())


class LanguageTests(TestCase):

    def setUp(self):
        cache.clear()
        self.member = make_member("lina")
        self.client.force_login(self.member)

    def test_french_by_default(self):
        response = self.client.get(reverse("offres"))
        self.assertContains(response, '<html lang="fr">')
        self.assertContains(response, "Offres de voyage")

    def test_switching_to_english_translates_the_site_and_is_remembered(self):
        response = self.client.post(reverse("set_language"), {"language": "en", "next": reverse("offres")}, follow=True)
        self.assertContains(response, '<html lang="en">')
        self.assertContains(response, "Travel offers")
        self.assertContains(response, 'class="is-active"')
        self.assertEqual(Account.objects.get(user=self.member).language, "en")

        response = self.client.get(reverse("demandes"))
        self.assertContains(response, "Delivery requests")

    def test_switch_works_for_visitors(self):
        self.client.logout()
        response = self.client.post(reverse("set_language"), {"language": "en", "next": reverse("login")}, follow=True)
        self.assertContains(response, "Good to see you again.")


class LegalPageTests(TestCase):
    def test_pages_open_without_an_account(self):
        for name, heading in [("legal_notice", "Mentions légales"),
                              ("terms", "Conditions d'utilisation"),
                              ("privacy", "Politique de confidentialité")]:
            response = self.client.get(reverse(name))
            self.assertContains(response, f"<h1>{heading}</h1>", html=True)

    def test_footer_links_on_every_page(self):
        response = self.client.get(reverse("login"))
        for name in ("legal_notice", "terms", "privacy"):
            self.assertContains(response, f'href="{reverse(name)}"')

    def test_english_version(self):
        self.client.post(reverse("set_language"), {"language": "en", "next": "/"})
        response = self.client.get(reverse("terms"))
        self.assertContains(response, "<h1>Terms of use</h1>", html=True)
        self.assertContains(response, "Prohibited items")

    def test_publisher_and_host_come_from_settings(self):
        response = self.client.get(reverse("legal_notice"))
        self.assertContains(response, "seront indiquées ici")
        with self.settings(LEGAL_PUBLISHER="Jean Exemple", LEGAL_HOST="Hébergeur SAS, 1 rue X"):
            response = self.client.get(reverse("legal_notice"))
        self.assertContains(response, "Jean Exemple")
        self.assertContains(response, "Hébergeur SAS, 1 rue X")
        self.assertNotContains(response, "seront indiquées ici")

    def test_register_page_links_the_terms(self):
        response = self.client.get(reverse("register"))
        self.assertContains(response, "18 ans ou plus")
        self.assertContains(response, f'href="{reverse("terms")}"')


class LinkPreviewTests(TestCase):
    def test_every_page_has_a_full_preview(self):
        response = self.client.get(reverse("login"))
        self.assertContains(response, '<meta property="og:title" content="LeBonEtranger · Quelqu’un fait déjà le trajet">', html=True)
        self.assertContains(response, 'content="http://testserver/static/accounts/img/share.jpg"')
        self.assertContains(response, '<meta property="og:url" content="http://testserver/login/">', html=True)
        self.assertContains(response, 'rel="apple-touch-icon"')

    def test_preview_in_english(self):
        self.client.post(reverse("set_language"), {"language": "en", "next": "/"})
        response = self.client.get(reverse("terms"))
        self.assertContains(response, "Someone is already making the trip")
        self.assertContains(response, 'content="en_GB"')
