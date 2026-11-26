from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("register/", views.create_account, name="register"),
    path("home/", views.home, name="home"),
    path("login/", views.user_login, name="login"),
    path("logout/",auth_views.LogoutView.as_view(),name="logout"),
    path(
    "password-reset/",
    views.RateLimitedPasswordResetView.as_view(
        template_name="accounts/password_reset.html",
        email_template_name="accounts/password_reset_email.txt",
        subject_template_name="accounts/password_reset_subject.txt",
        success_url="/password-reset/done/",
    ),
    name="password_reset",
),

    path(
    "password-reset/done/",
    auth_views.PasswordResetDoneView.as_view(
        template_name="accounts/password_reset_done.html",
    ),
    name="password_reset_done",
),

    path(
    "password-reset/confirm/<uidb64>/<token>/",
    auth_views.PasswordResetConfirmView.as_view(
        template_name="accounts/password_reset_confirm.html",
        success_url="/password-reset/complete/",
    ),
    name="password_reset_confirm",
),

    path(
    "password-reset/complete/",
    auth_views.PasswordResetCompleteView.as_view(
        template_name="accounts/password_reset_complete.html",
    ),
    name="password_reset_complete",
),

path(
    "verify-email/resend/",
    views.resend_verification,
    name="resend_verification"
),
path(
    "verify-email/<uidb64>/<token>/",
    views.verify_email,
    name="verify_email"
),
path("profile/<int:user_id>/", views.public_profile, name="public_profile"),
path("mon-compte/", views.account, name="account"),
path("langue/", views.switch_language, name="set_language"),
]

urlpatterns += [
    path("mentions-legales/", views.legal_page, {"page": "legal"}, name="legal_notice"),
    path("conditions-utilisation/", views.legal_page, {"page": "terms"}, name="terms"),
    path("confidentialite/", views.legal_page, {"page": "privacy"}, name="privacy"),
]
