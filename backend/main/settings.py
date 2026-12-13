import json
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


CPANEL_USERNAME = os.environ.get("CPANEL_USERNAME", "")
CPANEL_PASSWORD = os.environ.get("CPANEL_PASSWORD", "")
LOCAL_WORKSPACE_ROOT = os.environ.get("LOCAL_WORKSPACE_ROOT", "").strip()
GIT_SOURCE_ROOT = Path(os.environ.get("GIT_SOURCE_ROOT", "").strip() or Path.home() / ".fireploy-git")
GIT_WORKSPACE_CHECKOUTS = os.environ.get("GIT_WORKSPACE_CHECKOUTS", "").strip().lower() in {"true", "1", "yes"}
GIT_PROJECT_ROOT_HTTP_PROTECTED = os.environ.get("GIT_PROJECT_ROOT_HTTP_PROTECTED", "").strip().lower() in {"true", "1", "yes"}

MAX_DOMAINS_PER_USER = 5



USERS_REL_ROOT = "www/users"          # relative to HOSTING_HOME, which is what cPanel expects
PLATFORM_DOMAIN = os.environ.get("PLATFORM_DOMAIN", "").strip().lower()
WORKSPACE_MAX_MB = 500                # per user

try:
    DEPLOY_TRUSTED_SOURCES = json.loads(os.environ.get("DEPLOY_TRUSTED_SOURCES", "").strip() or "{}")
except ValueError as error:
    raise ImproperlyConfigured("DEPLOY_TRUSTED_SOURCES must be a JSON object.") from error
if not isinstance(DEPLOY_TRUSTED_SOURCES, dict):
    raise ImproperlyConfigured("DEPLOY_TRUSTED_SOURCES must be a JSON object.")


SECRET_KEY = os.environ.get("SECRET_KEY", "")
if not SECRET_KEY or SECRET_KEY == "replace-with-a-generated-secret":
    raise ImproperlyConfigured("Run python init_env.py or set SECRET_KEY in the environment.")

DEBUG = os.environ.get("DEBUG", "False").strip().lower() in {"true", "1", "yes"}


CPANEL_BASE_URL = os.environ.get("CPANEL_BASE_URL", "https://vacca.o2switch.net:2083")


def env_list(name):
    return [value.strip() for value in os.environ.get(name, "").split(",") if value.strip()]


ALLOWED_HOSTS = env_list("ALLOWED_HOSTS")
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS")
CORS_URLS_REGEX = r"^/api/.*$"

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "corsheaders",
    "allauth",
    "allauth.account",
    "allauth.headless",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "allauth.socialaccount.providers.github",
    "hosting.apps.HostingConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "main.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]
WSGI_APPLICATION = "main.wsgi.application"
ASGI_APPLICATION = "main.asgi.application"

DB_ENGINE = os.environ.get("DB_ENGINE", "sqlite").strip().lower()

if DB_ENGINE == "mysql":
    required_mysql_settings = ("MYSQL_DATABASE", "MYSQL_USER", "MYSQL_PASSWORD")
    missing_mysql_settings = [
        name for name in required_mysql_settings if not os.environ.get(name)
    ]
    if missing_mysql_settings:
        raise ImproperlyConfigured(
            "Set the following in backend/.env for MySQL: "
            + ", ".join(missing_mysql_settings)
        )

    mysql_options = {"charset": "utf8mb4", "connect_timeout": 5}
    mysql_ssl_ca = os.environ.get("MYSQL_SSL_CA", "").strip()
    if mysql_ssl_ca:
        mysql_options["ssl"] = {"ca": mysql_ssl_ca}
        mysql_options["ssl_mode"] = "VERIFY_IDENTITY"

    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": os.environ["MYSQL_DATABASE"],
            "USER": os.environ["MYSQL_USER"],
            "PASSWORD": os.environ["MYSQL_PASSWORD"],
            "HOST": os.environ.get("MYSQL_HOST", "").strip() or "127.0.0.1",
            "PORT": os.environ.get("MYSQL_PORT", "").strip() or "3306",
            "OPTIONS": mysql_options,
        },
    }
elif DB_ENGINE == "sqlite":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        },
    }
else:
    raise ImproperlyConfigured("DB_ENGINE must be sqlite or mysql.")

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en"
LANGUAGES = [("en", "English"), ("ar", "Arabic"), ("fr", "French"), ("es", "Spanish")]
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / Path(os.environ.get("DJANGO_STATIC_ROOT", "").strip() or "staticfiles").expanduser()
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Next.js proxies /api/ and /accounts/, including cookies and CSRF headers.
# In production, only a trusted reverse proxy should reach this application.
USE_X_FORWARDED_HOST = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://127.0.0.1:3000").rstrip("/")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS") or CORS_ALLOWED_ORIGINS
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_AGE = 60 * 60 * 24 * 7
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]
ACCOUNT_LOGIN_METHODS = {"email"}
# Keep allauth defaults in production; only failed-login lockouts are disabled locally.
ACCOUNT_RATE_LIMITS = {"login_failed": None} if DEBUG else {}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]
ACCOUNT_EMAIL_VERIFICATION = "mandatory"
ACCOUNT_UNIQUE_EMAIL = True
ACCOUNT_PREVENT_ENUMERATION = True
ACCOUNT_LOGIN_ON_EMAIL_CONFIRMATION = False
ACCOUNT_LOGIN_ON_PASSWORD_RESET = False
PASSWORD_RESET_TIMEOUT = 3600
ACCOUNT_LOGOUT_ON_PASSWORD_CHANGE = True
HEADLESS_ONLY = True
HEADLESS_ADAPTER = "hosting.adapters.LocalizedHeadlessAdapter"
HEADLESS_CLIENTS = ("browser",)
HEADLESS_FRONTEND_URLS = {
    "account_confirm_email": FRONTEND_URL + "/verify-email?key={key}",
    "account_reset_password": FRONTEND_URL + "/forgot-password",
    "account_reset_password_from_key": FRONTEND_URL + "/reset-password?key={key}",
    "account_signup": FRONTEND_URL + "/register",
    "socialaccount_login_error": FRONTEND_URL + "/auth/callback?error=provider",
}
LOGIN_REDIRECT_URL = FRONTEND_URL + "/dashboard"
SOCIALACCOUNT_EMAIL_AUTHENTICATION = False
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = False
SOCIALACCOUNT_PROVIDERS = {
    "google": {"SCOPE": ["profile", "email"], "AUTH_PARAMS": {"access_type": "online"}, "OAUTH_PKCE_ENABLED": True},
    "github": {"SCOPE": ["user:email"]},
}
for provider in ("google", "github"):
    client_id = os.environ.get(f"{provider.upper()}_CLIENT_ID", "")
    client_secret = os.environ.get(f"{provider.upper()}_CLIENT_SECRET", "")
    if client_id and client_secret:
        SOCIALACCOUNT_PROVIDERS[provider]["APPS"] = [{"client_id": client_id, "secret": client_secret}]

EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "Fireploy <noreply@localhost>")
EMAIL_HOST = os.environ.get("EMAIL_HOST", "")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", "True").lower() in {"true", "1", "yes"}
EMAIL_TIMEOUT = 10
