import datetime
import re
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from accounts.models import Account, email_is_verified
from accounts.tokens import email_verification_token
from posts.models import TravelOffer

User = get_user_model()

PASSWORD = "Voyage-Lyon-2026!"


def make_member(username, email, active=True, verified=True, **extra):
    user = User.objects.create_user(username, email, PASSWORD, is_active=active, **extra)
    Account.objects.create(
        user=user,
        tel="0612345678",
        email_verified_at=timezone.now() if verified else None,
    )
    return user


def registration_data(**overrides):
    data = {
        "fname": "Test",
        "lname": "User",
        "username": "testuser123",
        "email": "test123@example.com",
        "password": PASSWORD,
        "number": "+33 6 12 34 56 78",
    }
    data.update(overrides)
    return data


class RegistrationTests(TestCase):

    def setUp(self):
        cache.clear()

    def test_register_creates_inactive_account_and_sends_verification_email(self):
        response = self.client.post(reverse("register"), registration_data())

        self.assertTemplateUsed(response, "accounts/verification_sent.html")

        user = User.objects.get(username="testuser123")
        self.assertEqual(user.email, "test123@example.com")
        self.assertFalse(user.is_active)
        self.assertTrue(user.check_password(PASSWORD))
        self.assertIsNone(user.account.email_verified_at)

        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/verify-email/", mail.outbox[0].body)

    def test_verification_link_activates_the_account_once(self):
        self.client.post(reverse("register"), registration_data())
        link = re.search(r"http://testserver(/verify-email/\S+)", mail.outbox[0].body).group(1)

        response = self.client.get(link)
        self.assertTemplateUsed(response, "accounts/verify_email.html")

        user = User.objects.get(username="testuser123")
        self.assertTrue(user.is_active)
        self.assertIsNotNone(user.account.email_verified_at)

        # Clicking again is harmless.
        response = self.client.get(link)
        self.assertTemplateUsed(response, "accounts/verify_email.html")

    def test_old_link_cannot_reactivate_a_suspended_account(self):
        self.client.post(reverse("register"), registration_data())
        link = re.search(r"http://testserver(/verify-email/\S+)", mail.outbox[0].body).group(1)
        self.client.get(link)

        user = User.objects.get(username="testuser123")
        user.is_active = False  # suspended by a moderator
        user.save()

        response = self.client.get(link)
        self.assertTemplateUsed(response, "accounts/verification_failed.html")
        user.refresh_from_db()
        self.assertFalse(user.is_active)

    def test_verification_token_depends_on_secret_user_data(self):
        user = make_member("alice", "alice@example.com", active=False, verified=False)
        token = email_verification_token.make_token(user)
        self.assertTrue(email_verification_token.check_token(user, token))

        user.set_password("Another-Password-2026!")
        self.assertFalse(email_verification_token.check_token(user, token))

    def test_invalid_link_shows_failure_page(self):
        response = self.client.get(reverse("verify_email", args=["MTIz", "bad-token"]))
        self.assertTemplateUsed(response, "accounts/verification_failed.html")

    def test_failed_email_does_not_leave_a_blocked_account(self):
        with mock.patch("accounts.views.send_mail", side_effect=OSError("SMTP down")):
            response = self.client.post(reverse("register"), registration_data())

        self.assertEqual(response.status_code, 200)
        self.assertIn("Votre compte n'a pas été créé", " ".join(response.context["errors"]))
        self.assertFalse(User.objects.filter(email="test123@example.com").exists())

        # The same person can try again straight away.
        response = self.client.post(reverse("register"), registration_data())
        self.assertTemplateUsed(response, "accounts/verification_sent.html")

    def test_errors_are_in_french_and_typed_values_are_kept(self):
        response = self.client.post(
            reverse("register"),
            registration_data(password="court", username="Jean Dupont!"),
        )

        self.assertEqual(response.status_code, 200)
        errors = " ".join(response.context["errors"])
        self.assertIn("Ce mot de passe est trop court", errors)
        self.assertIn("nom d’utilisateur", errors.replace("'", "’").lower())
        # Fields are re-filled, except the password.
        self.assertContains(response, 'value="test123@example.com"')
        self.assertNotContains(response, 'value="court"')

    def test_email_already_used_is_rejected_case_insensitively(self):
        make_member("bob", "bob@example.com")
        response = self.client.post(reverse("register"), registration_data(email="BOB@example.com"))
        self.assertIn("Il existe déjà un compte avec cet e-mail", " ".join(response.context["errors"]))

    def test_invalid_phone_number_is_rejected(self):
        response = self.client.post(reverse("register"), registration_data(number="appelle-moi"))
        self.assertIn("numéro de téléphone valide", " ".join(response.context["errors"]))

    def test_registration_is_rate_limited(self):
        for i in range(5):
            self.client.post(reverse("register"), registration_data(username=f"u{i}", email=f"u{i}@example.com"))
        response = self.client.post(reverse("register"), registration_data(username="u9", email="u9@example.com"))
        self.assertIn("Trop de tentatives", " ".join(response.context["errors"]))
        self.assertFalse(User.objects.filter(username="u9").exists())


class LoginTests(TestCase):

    def setUp(self):
        cache.clear()
        self.user = make_member("loginuser", "login@example.com")

    def test_login_with_correct_email_and_password(self):
        response = self.client.post(reverse("login"), {"email": "Login@Example.com", "password": PASSWORD})
        self.assertRedirects(response, reverse("home"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)

    def test_login_returns_to_the_requested_page(self):
        response = self.client.post(
            reverse("login") + "?next=/offres/",
            {"email": "login@example.com", "password": PASSWORD, "next": "/offres/"},
        )
        self.assertRedirects(response, "/offres/")

    def test_login_ignores_external_next_urls(self):
        response = self.client.post(
            reverse("login"),
            {"email": "login@example.com", "password": PASSWORD, "next": "https://evil.example/"},
        )
        self.assertRedirects(response, reverse("home"))

    def test_login_with_wrong_password(self):
        response = self.client.post(reverse("login"), {"email": "login@example.com", "password": "nope"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["error"], "E-mail ou mot de passe incorrect.")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_empty_login_form_does_not_crash(self):
        response = self.client.post(reverse("login"), {})
        self.assertEqual(response.status_code, 200)
        self.assertIn("Veuillez saisir", response.context["error"])

    def test_unverified_member_is_told_to_verify(self):
        make_member("newbie", "newbie@example.com", active=False, verified=False)
        response = self.client.post(reverse("login"), {"email": "newbie@example.com", "password": PASSWORD})
        self.assertIn("pas encore vérifiée", response.context["error"])
        self.assertContains(response, reverse("resend_verification"))

    def test_suspended_member_is_told_the_account_is_suspended(self):
        make_member("banned", "banned@example.com", active=False, verified=True)
        response = self.client.post(reverse("login"), {"email": "banned@example.com", "password": PASSWORD})
        self.assertIn("suspendu", response.context["error"])

    def test_login_is_rate_limited_per_email(self):
        for _ in range(10):
            self.client.post(reverse("login"), {"email": "login@example.com", "password": "wrong"})
        response = self.client.post(reverse("login"), {"email": "login@example.com", "password": PASSWORD})
        self.assertIn("Trop de tentatives", response.context["error"])
        self.assertNotIn("_auth_user_id", self.client.session)


class ResendVerificationTests(TestCase):

    def setUp(self):
        cache.clear()

    def test_unverified_member_receives_a_new_link(self):
        make_member("newbie", "newbie@example.com", active=False, verified=False)
        response = self.client.post(reverse("resend_verification"), {"email": "newbie@example.com"})
        self.assertTrue(response.context["sent"])
        self.assertEqual(len(mail.outbox), 1)

    def test_suspended_member_receives_nothing(self):
        make_member("banned", "banned@example.com", active=False, verified=True)
        response = self.client.post(reverse("resend_verification"), {"email": "banned@example.com"})
        self.assertTrue(response.context["sent"])  # same answer as for anyone else
        self.assertEqual(len(mail.outbox), 0)

    def test_unknown_address_gets_the_same_answer(self):
        response = self.client.post(reverse("resend_verification"), {"email": "nobody@example.com"})
        self.assertTrue(response.context["sent"])
        self.assertEqual(len(mail.outbox), 0)


class PasswordResetTests(TestCase):

    def setUp(self):
        cache.clear()
        self.user = make_member("alice", "alice@example.com")

    def test_confirm_page_explains_why_the_new_password_is_refused(self):
        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        token = default_token_generator.make_token(self.user)
        response = self.client.get(reverse("password_reset_confirm", args=[uid, token]), follow=True)
        form_url = response.redirect_chain[-1][0]

        response = self.client.post(form_url, {"new_password1": "Abcdef-123456!", "new_password2": "different"})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "class=\"error\"")
        self.assertContains(response, "Les deux mots de passe ne correspondent pas")

    def test_reset_request_sends_one_email(self):
        response = self.client.post(reverse("password_reset"), {"email": "alice@example.com"})
        self.assertRedirects(response, reverse("password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)

    def test_reset_requests_are_rate_limited(self):
        for _ in range(5):
            self.client.post(reverse("password_reset"), {"email": "alice@example.com"})
        response = self.client.post(reverse("password_reset"), {"email": "alice@example.com"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Trop de tentatives")
        self.assertEqual(len(mail.outbox), 5)


class PublicPageTests(TestCase):

    def setUp(self):
        cache.clear()
        self.member = make_member("karim", "karim@example.com")
        self.offer = TravelOffer.objects.create(
            user=self.member,
            date=timezone.localdate() + datetime.timedelta(days=5),
            airport="Paris CDG",
            airport2="Beyrouth",
            departure="10:00",
            poids=5,
        )

    def test_logged_out_visitors_are_sent_to_login_instead_of_an_error(self):
        for url in [
            reverse("public_profile", args=[self.member.id]),
            reverse("announcement_detail", args=["travel", self.offer.id]),
        ]:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302, url)
            self.assertTrue(response.url.startswith(reverse("login")), url)

    def test_members_can_see_a_profile(self):
        viewer = make_member("camille", "camille@example.com")
        self.client.force_login(viewer)
        response = self.client.get(reverse("public_profile", args=[self.member.id]))
        self.assertContains(response, "karim")
        self.assertContains(response, "Paris CDG")

    def test_account_without_account_row_counts_as_verified_when_active(self):
        admin = User.objects.create_superuser("admin", "admin@example.com", PASSWORD)
        self.assertTrue(email_is_verified(admin))
