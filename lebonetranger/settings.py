"""
Django settings for the LeBonEtranger project.

Every value that differs between your computer and a production server is
read from environment variables (or from the .env file next to manage.py).
Without any variables set, the defaults below reproduce the previous local
development setup exactly. See .env for the production values.

https://docs.djangoproject.com/en/6.0/ref/settings/
"""

import os
import sys
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Read .env next to manage.py; if it is not there, search the folders above
# this file, as the original project did.
load_dotenv(BASE_DIR / ".env")
load_dotenv()


def env_str(name, default=None):
    """An environment value, or the default when it is missing or left empty."""
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return value.strip()


def env_bool(name, default):
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name, default):
    value = os.getenv(name)
    if not value:
        return default
    return [item.strip() for item in value.split(",") if item.strip()]


# SECURITY WARNING: don't run with debug turned on in production!
# Defaults to True so local development keeps working; set DJANGO_DEBUG=False
# on any server that other people can reach.
DEBUG = env_bool("DJANGO_DEBUG", True)

# This development key has been shared and must never be used in production.
_DEV_SECRET_KEY = 'django-insecure-rqwb9qekc+)&me3fs@5t)!frkz#-8=*k#=vk5@alb$2m=*=j)i'
SECRET_KEY = env_str("DJANGO_SECRET_KEY", _DEV_SECRET_KEY)

if not DEBUG and SECRET_KEY == _DEV_SECRET_KEY:
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY must be set to a new random value when DJANGO_DEBUG is False. "
        "Generate one with: python -c \"from django.core.management.utils import "
        "get_random_secret_key; print(get_random_secret_key())\""
    )

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", ["localhost", "127.0.0.1"])

CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", [])

# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'accounts',
    'posts',
    'messaging',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    # Serves the files gathered by collectstatic (CSS, JS) in production.
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    # Picks French or English from the FR/EN switch (cookie), then the browser.
    'django.middleware.locale.LocaleMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'lebonetranger.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates']
        ,
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.template.context_processors.i18n',
                'accounts.context_processors.ui_strings',
                'accounts.context_processors.social_links',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'messaging.context_processors.unread_conversation_count',
            ],
        },
    },
]

WSGI_APPLICATION = 'lebonetranger.wsgi.application'


# Database
# https://docs.djangoproject.com/en/6.0/ref/settings/#databases

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}


# Password validation
# https://docs.djangoproject.com/en/6.0/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

AUTHENTICATION_BACKENDS = [
    "accounts.backends.EmailBackend",
    "django.contrib.auth.backends.ModelBackend",
]


# Internationalization
# https://docs.djangoproject.com/en/6.0/topics/i18n/

# The site is written in French, with an English translation in locale/.
# Visitors switch with the FR/EN button; French is the default.
LANGUAGE_CODE = 'fr'

LANGUAGES = [
    ('fr', 'Français'),
    ('en', 'English'),
]

LOCALE_PATHS = [BASE_DIR / 'locale']

TIME_ZONE = 'Europe/Paris'

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.0/howto/static-files/

STATIC_URL = 'static/'
# Where `python manage.py collectstatic` gathers files for the production web server.
STATIC_ROOT = BASE_DIR / "staticfiles"

# Files sent in conversations. Never served directly: only through a view
# that checks the visitor is one of the two people in the conversation.
# (On PythonAnywhere, do NOT add a static-files mapping for this folder.)
MEDIA_ROOT = BASE_DIR / "media"
MEDIA_URL = "/media/"

# Compressed files with a fingerprint in the name (site.3f9a1c.css), so
# browsers can cache them for a long time and still get each new version.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
# Tests run without collectstatic, so they use the plain file names.
if len(sys.argv) > 1 and sys.argv[1] == "test":
    STORAGES["staticfiles"] = {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}

LOGIN_URL = "/login/"
LOGOUT_REDIRECT_URL = "/login/"

EMAIL_BACKEND = env_str(
    "DJANGO_EMAIL_BACKEND",
    "django.core.mail.backends.smtp.EmailBackend",
)

EMAIL_HOST = "smtp-relay.brevo.com"
EMAIL_PORT = 587
EMAIL_USE_TLS = True
# Without a timeout, a stuck SMTP connection would hang the request forever.
EMAIL_TIMEOUT = 15

EMAIL_HOST_USER = env_str("BREVO_SMTP_LOGIN")
EMAIL_HOST_PASSWORD = env_str("BREVO_SMTP_KEY")

# An address on your own domain, verified as a sender in Brevo.
DEFAULT_FROM_EMAIL = env_str("DEFAULT_FROM_EMAIL", "LeBonEtranger <no-reply@lebonetranger.com>")


# Legal pages (mentions légales, conditions, confidentialité)
# Address shown for questions, privacy requests and illegal-content reports.
SITE_CONTACT_EMAIL = env_str("SITE_CONTACT_EMAIL", "contact@lebonetranger.com")
# Publisher's name. Leave empty if you publish as a private individual: the
# page then says your details were given to the host (allowed by French law).
LEGAL_PUBLISHER = env_str("LEGAL_PUBLISHER", "")
# Host's name, address and phone, as the host company gives them.
LEGAL_HOST = env_str("LEGAL_HOST", "")

# Social links shown in the footer of every page. Empty hides the link.
INSTAGRAM_URL = env_str("INSTAGRAM_URL", "https://www.instagram.com/lebonetranger/")


# Production security
# These only apply when DEBUG is False, so local development is unchanged.
# https://docs.djangoproject.com/en/6.0/howto/deployment/checklist/

if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", True)
    # Start low; raise to 31536000 (one year) once HTTPS is confirmed stable.
    SECURE_HSTS_SECONDS = int(env_str("DJANGO_SECURE_HSTS_SECONDS", "3600"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS", False)
    if env_bool("DJANGO_BEHIND_HTTPS_PROXY", False):
        # Needed on hosts where a proxy terminates HTTPS (Render, Railway, Heroku...).
        SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Behind such a proxy, every request comes from the proxy's address, so the
# rate limiter must read the visitor's address from X-Forwarded-For instead.
RATELIMIT_USE_FORWARDED_FOR = env_bool("DJANGO_BEHIND_HTTPS_PROXY", False)


# Errors are written to the server log. Without this, Django stays silent
# about crashes once DEBUG is False and no ADMINS are configured.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "console": {"class": "logging.StreamHandler"},
    },
    "loggers": {
        "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
        "lebonetranger": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}

# Simple in-memory cache, used by the login/registration rate limits.
# With several server processes, switch to a shared cache (Redis or the database cache).
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "lebonetranger",
    }
}