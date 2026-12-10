"""
Alumni Connect settings.

One settings file for every environment. Values come from the .env file next
to manage.py. Development values are active there; the production lines are
written out and commented, ready to switch on.
"""
from pathlib import Path
import os
import re

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env(name, default=""):
    return os.environ.get(name, default)


def env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    return value.strip().lower() == "true"


def env_int(name, default=0):
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def env_list(name):
    return [item.strip() for item in env(name).split(",") if item.strip()]


# ─────────────────────────────────────────────────────────────
# CORE
# ─────────────────────────────────────────────────────────────
SECRET_KEY = env("SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY is missing from .env")

DEBUG = env_bool("DEBUG", False)
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS") or ["localhost", "127.0.0.1"]
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")
SITE_URL = env("SITE_URL", "http://127.0.0.1:8000").rstrip("/")

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "accounts",
    "profiles",
    "content",
    "events",
    "jobs",
    "mentoring",
    "giving",
    "siteconfig",
    "audit",
    "emails",
    "website",
    "dashboard",
    "portal",
    "feed",
    "network",
    "messaging",
    "notifications",
    "tastes",
    "scheduling",
    "assessments",
    "hiring",
    "mentorship",
    "eventdesk",
    "rest_framework",
    "api",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "alumniconnect.middleware.FriendlyErrorsMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "audit.middleware.BlockedAddressMiddleware",
    "alumniconnect.middleware.AreaSessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "alumniconnect.middleware.SecurityHeadersMiddleware",
    "api.middleware.AppVersionMiddleware",
    "alumniconnect.middleware.PrivatePathMiddleware",
    "accounts.middleware.StaffAreaMiddleware",
    "portal.middleware.MemberAreaMiddleware",
    "alumniconnect.middleware.HtmlMinifyMiddleware",
]

ROOT_URLCONF = "alumniconnect.urls"
WSGI_APPLICATION = "alumniconnect.wsgi.application"
ASGI_APPLICATION = "alumniconnect.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "alumniconnect.context_processors.site",
                "dashboard.context.nav",
                "portal.context.portal",
            ],
        },
    },
]

# ─────────────────────────────────────────────────────────────
# DATABASE
# sqlite on the development machine, PostgreSQL on the server
# ─────────────────────────────────────────────────────────────
if env("DB_ENGINE", "sqlite") == "postgres":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env("DB_NAME"),
            "USER": env("DB_USER"),
            "PASSWORD": env("DB_PASSWORD"),
            "HOST": env("DB_HOST", "127.0.0.1"),
            "PORT": env("DB_PORT", "5432"),
            "CONN_MAX_AGE": env_int("DB_CONN_MAX_AGE", 60),
            "CONN_HEALTH_CHECKS": True,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
            "CONN_MAX_AGE": 0,
            "OPTIONS": {
                "transaction_mode": "IMMEDIATE",
                "timeout": 20,
                "init_command": "PRAGMA journal_mode=WAL;PRAGMA synchronous=NORMAL;",
            },
        }
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ─────────────────────────────────────────────────────────────
# CACHE AND SESSIONS
# Redis on the server, memory on the development machine
# ─────────────────────────────────────────────────────────────
REDIS_URL = env("REDIS_URL")
if REDIS_URL:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": REDIS_URL}}
    SESSION_ENGINE = "django.contrib.sessions.backends.cached_db"
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# ─────────────────────────────────────────────────────────────
# ACCOUNTS AND PASSWORDS
# ─────────────────────────────────────────────────────────────
AUTH_USER_MODEL = "accounts.User"
LOGIN_URL = "dashboard:login"
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ─────────────────────────────────────────────────────────────
# LANGUAGE AND TIME
# ─────────────────────────────────────────────────────────────
LANGUAGE_CODE = "en-gb"
TIME_ZONE = "Africa/Dar_es_Salaam"
USE_I18N = False
USE_TZ = True

# ─────────────────────────────────────────────────────────────
# STATIC AND MEDIA
# ─────────────────────────────────────────────────────────────
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
# Files members attach to posts. Served only through the portal, never from /media/.
PRIVATE_MEDIA_ROOT = BASE_DIR / "private_media"
# Full backups made from the management portal. Never served from a public address.
BACKUP_ROOT = BASE_DIR / "backups"
BACKUPS_KEPT = 5
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
FILE_UPLOAD_PERMISSIONS = 0o644

# ─────────────────────────────────────────────────────────────
# EMAIL
# ─────────────────────────────────────────────────────────────
EMAIL_BACKEND = env("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST")
EMAIL_PORT = env_int("EMAIL_PORT", 465)
EMAIL_HOST_USER = env("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD")
EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL", False)
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", False)
EMAIL_TIMEOUT = 20
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "Alumni Connect <info@alumniconnect.co.tz>")
SERVER_EMAIL = DEFAULT_FROM_EMAIL

# ─────────────────────────────────────────────────────────────
# PAYMENTS (AzamPay)
# ─────────────────────────────────────────────────────────────
AZAMPAY_SANDBOX = env_bool("AZAMPAY_SANDBOX", True)
AZAMPAY_APP_NAME = env("AZAMPAY_APP_NAME")
AZAMPAY_CLIENT_ID = env("AZAMPAY_CLIENT_ID")
AZAMPAY_CLIENT_SECRET = env("AZAMPAY_CLIENT_SECRET")
AZAMPAY_API_KEY = env("AZAMPAY_API_KEY")
AZAMPAY_CALLBACK_TOKEN = env("AZAMPAY_CALLBACK_TOKEN")
# Selcom checkout: cards and mobile money on Selcom's own page.
SELCOM_BASE_URL = env("SELCOM_BASE_URL", "https://apigw.selcommobile.com")
SELCOM_VENDOR = env("SELCOM_VENDOR")
SELCOM_API_KEY = env("SELCOM_API_KEY")
SELCOM_API_SECRET = env("SELCOM_API_SECRET")
SELCOM_WEBHOOK_TOKEN = env("SELCOM_WEBHOOK_TOKEN")

# Firebase push for Android and iPhone: the full path of the service
# account JSON file from Firebase. Leave empty to keep push off.
FIREBASE_CREDENTIALS = env("FIREBASE_CREDENTIALS")

# Sign in with Google. The web client ID and secret come from Google Cloud,
# APIs and Services, Credentials, an OAuth client of type Web application.
# The apps send ID tokens made for the web client ID, or for an extra client
# ID listed in GOOGLE_APP_CLIENT_IDS (the iPhone client ID, for example).
GOOGLE_CLIENT_ID = env("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = env("GOOGLE_CLIENT_SECRET")
GOOGLE_APP_CLIENT_IDS = env_list("GOOGLE_APP_CLIENT_IDS")

# Secret part of the link a free outside scheduler opens to send pledge
# reminders, for hosting without scheduled tasks. Empty turns the link off.
TASK_KEY = env("TASK_KEY")

# ─────────────────────────────────────────────────────────────
# SECURITY
# ─────────────────────────────────────────────────────────────
SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", False)
SESSION_COOKIE_SECURE = env_bool("SECURE_COOKIES", False)
CSRF_COOKIE_SECURE = env_bool("SECURE_COOKIES", False)
SECURE_HSTS_SECONDS = env_int("SECURE_HSTS_SECONDS", 0)
SECURE_HSTS_INCLUDE_SUBDOMAINS = SECURE_HSTS_SECONDS > 0
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https") if env_bool("BEHIND_PROXY", False) else None
SESSION_COOKIE_NAME = "ac_member"

# ─────────────────────────────────────────────────────────────
# MOBILE APP API
# Bearer tokens only, JSON in and out, one error shape. Access tokens
# last ten minutes; refresh tokens change on every use.
# ─────────────────────────────────────────────────────────────
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["api.auth.BearerAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["api.auth.IsMember"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser", "rest_framework.parsers.FormParser", "rest_framework.parsers.MultiPartParser"],
    "EXCEPTION_HANDLER": "api.errors.handle_errors",
    "UNAUTHENTICATED_USER": "django.contrib.auth.models.AnonymousUser",
    # A ceiling on requests, so a copied token or a script cannot hammer the API.
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.AnonRateThrottle", "rest_framework.throttling.UserRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {"anon": env("API_ANON_RATE", "120/min"), "user": env("API_USER_RATE", "1200/min")},
}
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_HTTPONLY = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
# The staff area sits at a path only staff know: set MANAGEMENT_PATH in .env
# to something hard to guess. MANAGEMENT_IPS, separated by commas, limits it
# to the office or VPN addresses; everyone else gets a plain not found page.
MANAGEMENT_PATH = re.sub(r"[^a-z0-9-]", "", env("MANAGEMENT_PATH", "management").lower()) or "management"
MANAGEMENT_IPS = [ip.strip() for ip in env("MANAGEMENT_IPS").split(",") if ip.strip()]

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", "WARNING")},
}
CSRF_FAILURE_VIEW = "website.views.csrf_failure"
