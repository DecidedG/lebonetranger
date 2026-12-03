import logging
import datetime

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout, update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import (
    url_has_allowed_host_and_scheme,
    urlsafe_base64_decode,
    urlsafe_base64_encode,
)
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST
from django.views.i18n import set_language

from posts.models import ElderlyRequest, PackageRequest, TravelOffer

from . import ratelimit
from .phone import split_phone
from .forms import AccountDetailsForm, RegisterForm, ResendVerificationForm
from .models import Account, email_is_verified
from .tokens import email_verification_token

logger = logging.getLogger("lebonetranger")
User = get_user_model()

def rate_limited_message():
    return _("Trop de tentatives en peu de temps. Veuillez patienter quelques minutes avant de réessayer.")


def send_verification_email(request, user):
    """Email the member a link that activates their account."""
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = email_verification_token.make_token(user)

    verification_url = request.build_absolute_uri(
        reverse("verify_email", kwargs={"uidb64": uid, "token": token})
    )

    email_message = render_to_string(
        "accounts/email_verification_email.txt",
        {"verification_link": verification_url},
    )

    send_mail(
        subject=_("Vérification de votre adresse e-mail - LeBonEtranger"),
        message=email_message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )


def create_account(request):
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        # Typed values are sent back to the page so nothing has to be retyped.
        values = {
            key: request.POST.get(key, "")
            for key in ("fname", "lname", "username", "email", "dial", "dial_other", "number")
        }

        if ratelimit.hit("register", ratelimit.client_ip(request), limit=5, window_seconds=3600):
            return render(request, "accounts/register.html", {
                "errors": [rate_limited_message()],
                "values": values,
            })

        form = RegisterForm(request.POST)
        if not form.is_valid():
            errors = [error for field_errors in form.errors.values() for error in field_errors]
            return render(request, "accounts/register.html", {
                "errors": errors,
                "values": values,
            })

        data = form.cleaned_data
        try:
            with transaction.atomic():
                user = User.objects.create_user(
                    username=data["username"],
                    email=data["email"],
                    password=data["password"],
                    first_name=data["fname"],
                    last_name=data["lname"],
                    is_active=False,
                )
                Account.objects.create(user=user, tel=data["number"], language=_current_language())
        except IntegrityError:
            # Two sign-ups with the same username at the same moment.
            return render(request, "accounts/register.html", {
                "errors": [_("Ce nom d'utilisateur vient d'être pris, veuillez en choisir un autre.")],
                "values": values,
            })

        try:
            send_verification_email(request, user)
        except Exception:
            # Without the email the account could never be activated, and the
            # address would stay blocked. Remove it so the person can retry.
            logger.exception("Could not send the verification email during registration")
            user.delete()
            return render(request, "accounts/register.html", {
                "errors": [_(
                    "Nous n'avons pas pu envoyer l'e-mail de vérification. "
                    "Votre compte n'a pas été créé : veuillez réessayer dans quelques minutes."
                )],
                "values": values,
            })

        return render(request, "accounts/verification_sent.html")

    return render(request, "accounts/register.html")


def verify_email(request, uidb64, token):
    try:
        uid = urlsafe_base64_decode(uidb64).decode()
        user = User.objects.select_related("account").get(pk=uid)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None

    if user is None:
        return render(request, "accounts/verification_failed.html")

    # A second click on a link that already worked: nothing to do.
    if user.is_active and email_is_verified(user):
        return render(request, "accounts/verify_email.html")

    if email_verification_token.check_token(user, token):
        with transaction.atomic():
            account, _ = Account.objects.get_or_create(user=user, defaults={"tel": ""})
            account.email_verified_at = timezone.now()
            account.save(update_fields=["email_verified_at"])
            user.is_active = True
            user.save(update_fields=["is_active"])

        return render(request, "accounts/verify_email.html")

    return render(request, "accounts/verification_failed.html")


def resend_verification(request):
    """
    Send a new verification link. The answer is the same whether or not the
    address exists, so the page cannot be used to discover members' emails.
    """
    form = ResendVerificationForm(request.POST or None)
    sent = False
    error = None

    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"].strip()

        too_many = (
            ratelimit.hit("resend-ip", ratelimit.client_ip(request), limit=10, window_seconds=3600)
            or ratelimit.hit("resend-email", email, limit=3, window_seconds=3600)
        )

        if too_many:
            error = rate_limited_message()
        else:
            user = (
                User.objects.select_related("account")
                .filter(email__iexact=email, is_active=False)
                .first()
            )
            # Suspended accounts (already verified) never get a new link.
            if user is not None and not email_is_verified(user):
                try:
                    send_verification_email(request, user)
                except Exception:
                    logger.exception("Could not resend the verification email")
            sent = True

    return render(request, "accounts/resend_verification.html", {
        "form": form,
        "sent": sent,
        "error": error,
    })


@login_required
def home(request):
    today = timezone.localdate()
    me = request.user
    return render(request, "accounts/home.html", {
        "next_trips": TravelOffer.objects.filter(date__gte=today, user__is_active=True)
        .exclude(user=me).select_related("user").order_by("date", "departure")[:3],
        "latest_requests": PackageRequest.objects.filter(date__gte=today, user__is_active=True)
        .exclude(user=me).select_related("user").order_by("-created_at")[:3],
        "my_counts": {
            "trips": TravelOffer.objects.filter(user=me, date__gte=today).count(),
            "requests": PackageRequest.objects.filter(user=me, date__gte=today).count()
            + ElderlyRequest.objects.filter(user=me, flight_date__gte=today).count(),
            "alerts": me.route_alerts.count(),
        },
    })


def _safe_next_url(request, candidate):
    if candidate and url_has_allowed_host_and_scheme(
        candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidate
    return None


def user_login(request):
    next_url = request.POST.get("next") or request.GET.get("next") or ""

    if request.user.is_authenticated:
        return redirect(_safe_next_url(request, next_url) or "home")

    context = {"next": next_url}

    if request.method == "POST":
        email = request.POST.get("email", "").strip()
        password = request.POST.get("password", "")
        context["email"] = email

        if not email or not password:
            context["error"] = _("Veuillez saisir votre adresse e-mail et votre mot de passe.")
            return render(request, "accounts/login.html", context)

        too_many = (
            ratelimit.hit("login-ip", ratelimit.client_ip(request), limit=50, window_seconds=900)
            or ratelimit.hit("login-email", email, limit=10, window_seconds=900)
        )
        if too_many:
            context["error"] = rate_limited_message()
            return render(request, "accounts/login.html", context)

        user = authenticate(request, email=email, password=password)

        if user:
            login(request, user)
            _remember_language(user)
            return redirect(_safe_next_url(request, next_url) or "home")

        # Explain why a correct password is refused, but only to someone who
        # knows the password, so this reveals nothing to a stranger.
        candidate = User.objects.select_related("account").filter(email__iexact=email).first()
        if candidate is not None and not candidate.is_active and candidate.check_password(password):
            if email_is_verified(candidate):
                context["error"] = _(
                    "Ce compte a été suspendu. Contactez l'équipe LeBonEtranger si vous pensez qu'il s'agit d'une erreur."
                )
            else:
                context["error"] = _(
                    "Votre adresse e-mail n'est pas encore vérifiée. "
                    "Cliquez sur le lien reçu par e-mail pour activer votre compte."
                )
                context["show_resend_link"] = True
        else:
            context["error"] = _("E-mail ou mot de passe incorrect.")

        return render(request, "accounts/login.html", context)

    return render(request, "accounts/login.html", context)


class RateLimitedPasswordResetView(auth_views.PasswordResetView):
    """Django's password reset view, limited so it cannot be used to flood inboxes."""

    def post(self, request, *args, **kwargs):
        if ratelimit.hit("password-reset", ratelimit.client_ip(request), limit=5, window_seconds=3600):
            form = self.get_form()
            form.is_valid()
            form.add_error(None, rate_limited_message())
            return self.form_invalid(form)
        return super().post(request, *args, **kwargs)


@login_required
def public_profile(request, user_id):
    profile_user = get_object_or_404(
        User.objects.annotate(
            average_rating=Avg("received_ratings__score"),
            rating_count=Count("received_ratings"),
        ),
        id=user_id,
        is_active=True
    )

    ratings = profile_user.received_ratings.select_related(
        "rater"
    ).order_by("-created_at")

    today = timezone.localdate()

    travel_offers = TravelOffer.objects.filter(
        user=profile_user,
        date__gte=today
    ).order_by("date", "departure")

    package_requests = PackageRequest.objects.filter(
        user=profile_user,
        date__gte=today
    ).order_by("date", "created_at")

    elderly_requests = ElderlyRequest.objects.filter(
        user=profile_user,
        flight_date__gte=today
    ).order_by("flight_date", "heure")

    return render(request, "accounts/public_profile.html", {
        "profile_user": profile_user,
        "ratings": ratings,
        "travel_offers": travel_offers,
        "package_requests": package_requests,
        "elderly_requests": elderly_requests,
    })


def _current_language():
    return (get_language() or settings.LANGUAGE_CODE)[:8]


def _remember_language(user):
    """Keep the member's language so e-mails we send later use it too."""
    Account.objects.filter(user=user).exclude(language=_current_language()).update(language=_current_language())


@require_POST
def switch_language(request):
    """Django's set_language, plus remembering the choice for logged-in members."""
    response = set_language(request)
    if request.user.is_authenticated:
        language = request.POST.get("language", "")
        if language in dict(settings.LANGUAGES):
            Account.objects.filter(user=request.user).update(language=language)
    return response


@login_required
def account(request):
    """Mon compte: details, e-mail preferences, route alerts, password, deleting the account."""
    me = request.user
    acct, _created = Account.objects.get_or_create(user=me, defaults={"tel": ""})
    section = request.POST.get("section", "") if request.method == "POST" else ""

    dial, national = split_phone(acct.tel)
    details_form = AccountDetailsForm(initial={
        "first_name": me.first_name, "last_name": me.last_name, "dial": dial, "tel": national,
    })
    password_form = PasswordChangeForm(me)
    delete_error = None

    if section == "details":
        details_form = AccountDetailsForm(request.POST)
        if details_form.is_valid():
            data = details_form.cleaned_data
            me.first_name, me.last_name = data["first_name"], data["last_name"]
            me.save(update_fields=["first_name", "last_name"])
            acct.tel = data["tel"]
            acct.save(update_fields=["tel"])
            messages.success(request, _("Vos informations sont enregistrées."))
            return redirect("account")

    elif section == "emails":
        acct.notify_messages = request.POST.get("notify_messages") == "on"
        acct.notify_alerts = request.POST.get("notify_alerts") == "on"
        acct.save(update_fields=["notify_messages", "notify_alerts"])
        messages.success(request, _("Vos préférences d'e-mail sont enregistrées."))
        return redirect(reverse("account") + "#emails")

    elif section == "password":
        password_form = PasswordChangeForm(me, request.POST)
        if password_form.is_valid():
            password_form.save()
            update_session_auth_hash(request, password_form.user)  # stay logged in
            messages.success(request, _("Votre mot de passe est modifié."))
            return redirect("account")

    elif section == "delete":
        if not me.check_password(request.POST.get("password", "")):
            delete_error = _("Mot de passe incorrect.")
        elif request.POST.get("confirm") != "on":
            delete_error = _("Cochez la case pour confirmer.")
        else:
            logout(request)
            me.delete()  # cascades to listings, messages, ratings and alerts
            messages.success(request, _("Votre compte et vos annonces sont supprimés. Merci d'être passé par LeBonEtranger."))
            return redirect("login")

    has_errors = details_form.errors or password_form.errors or delete_error
    return render(request, "accounts/account.html", {
        "acct": acct,
        "alerts": me.route_alerts.all(),
        "details_form": details_form,
        "password_form": password_form,
        "delete_error": delete_error,
        "section": section,
    }, status=400 if has_errors else 200)


# Legal pages ---------------------------------------------------------------

# Change this date whenever the text of a legal page changes.
LEGAL_UPDATED = datetime.date(2026, 12, 3)
LEGAL_PAGES = {"legal", "terms", "privacy"}


def legal_page(request, page):
    """Mentions légales, conditions and privacy policy, written once per language."""
    if page not in LEGAL_PAGES:
        raise Http404
    lang = "en" if (get_language() or "fr").startswith("en") else "fr"
    return render(request, f"accounts/legal/{lang}/{page}.html", {
        "page": page,
        "updated": LEGAL_UPDATED,
        "contact_email": settings.SITE_CONTACT_EMAIL,
        "publisher": settings.LEGAL_PUBLISHER,
        "host": settings.LEGAL_HOST,
    })
