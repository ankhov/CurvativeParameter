"""Настройки Django. Всё, что различается между машинами, берётся из окружения."""
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY") or ("dev-only-insecure-key" if DEBUG else None)
if not SECRET_KEY:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY обязателен при DJANGO_DEBUG=0")
ALLOWED_HOSTS = [h for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "main",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "main.language.interface_language",
    "main.security.StandSecurity",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

CSRF_FAILURE_VIEW = "main.errors.csrf_failure"
STAND_SOCKET = os.environ.get("STAND_SOCKET") == "1"
SOLVER_PROCESS = os.environ.get("SOLVER_PROCESS") == "1"
if STAND_SOCKET:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

ROOT_URLCONF = "website.urls"
if os.environ.get("DJANGO_STAND_STATIC") == "1":
    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "builtins": ["main.templatetags.interface"],
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "website.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.environ.get("DJANGO_DB_PATH", BASE_DIR / "db.sqlite3"),
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "ru"
LANGUAGES = [("ru", "Русский"), ("en", "English")]
LANGUAGE_COOKIE_AGE = 31536000
TIME_ZONE = "Europe/Moscow"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "website.assets.VersionedStaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "home"

DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
LOGIN_PER_MINUTE = int(os.environ.get("LOGIN_PER_MINUTE", "20"))
CALCULATIONS_PER_MINUTE = int(os.environ.get("CALCULATIONS_PER_MINUTE", "60"))

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"audit": {"format": "{asctime} {message}", "style": "{"}},
    "handlers": {"audit": {"class": "logging.StreamHandler", "formatter": "audit"}},
    "loggers": {"stand.audit": {"handlers": ["audit"], "level": "INFO", "propagate": False}},
}

if not DEBUG:
    SECURE_SSL_REDIRECT = True
    try:
        SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_HSTS_SECONDS", "0"))
        if SECURE_HSTS_SECONDS < 0:
            raise ValueError
    except ValueError as exc:
        raise ImproperlyConfigured("DJANGO_HSTS_SECONDS must be a non-negative integer") from exc
    LOGGING["handlers"]["discard"] = {"class": "logging.NullHandler"}
    LOGGING["loggers"]["django"] = {"handlers": ["discard"], "propagate": False}
    LOGGING["loggers"]["django.server"] = {"handlers": ["discard"], "propagate": False}
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True

FIT_ANALYTICS = os.environ.get("FIT_ANALYTICS", "0") == "1"

# Allowed (source, medium, campaign) tuples for links to quick fit.
FIT_UTM_LINKS = {("telegram", "chat", "demo"), ("presentation", "qr", "demo")}

PUBLIC_ORIGIN = os.environ.get("PUBLIC_ORIGIN", "https://curvativeparameter.ru").rstrip("/")
