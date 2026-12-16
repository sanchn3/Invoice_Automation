"""
Base Django settings for invoice_automation.

Load order:
  1. web/.env (via dotenv, override=True) — secrets win over environment
  2. Startup guard — fail fast if wrong project
  3. Everything else
"""

import os
import sys
import urllib.parse as _up
from pathlib import Path

from dotenv import load_dotenv
from django.core.exceptions import ImproperlyConfigured

# ---------------------------------------------------------------------------
# 1. Paths
# ---------------------------------------------------------------------------
# BASE_DIR = web/
BASE_DIR = Path(__file__).resolve().parents[2]
# REPO_ROOT = invoice_automation/
REPO_ROOT = BASE_DIR.parent

# ---------------------------------------------------------------------------
# 2. Load web/.env FIRST with override=True so secrets always win
# ---------------------------------------------------------------------------
load_dotenv(BASE_DIR / ".env", override=True)

# ---------------------------------------------------------------------------
# 3. Insert repo root into sys.path so legacy modules (config, data_manager)
#    are importable from Phase 3+ views.
# ---------------------------------------------------------------------------
sys.path.insert(0, str(REPO_ROOT))

# ---------------------------------------------------------------------------
# 4. Startup guard — raises ImproperlyConfigured if pointed at wrong project
# ---------------------------------------------------------------------------
_REF = "lnlwtuelhggnurskkhdj"
for _var in ("DATABASE_URL", "SUPABASE_URL"):
    if _REF not in os.environ.get(_var, ""):
        raise ImproperlyConfigured(
            f"{_var} must reference project '{_REF}'. "
            "Check web/.env and ensure the correct Supabase project is configured."
        )
if not os.environ.get("SUPABASE_SERVICE_ROLE_KEY"):
    raise ImproperlyConfigured("SUPABASE_SERVICE_ROLE_KEY is not set in web/.env")

# ---------------------------------------------------------------------------
# 5. Core settings
# ---------------------------------------------------------------------------
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "/login/"

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "apps.core.apps.CoreConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.core.middleware.LoginRequiredMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# ---------------------------------------------------------------------------
# 6. Database — manual URL parse (no dj-database-url dep)
#    search_path=staff,public:
#      - all Django tables (auth_user, django_migrations, …) land in staff
#      - existing invoice tables remain in public
# ---------------------------------------------------------------------------
_db = _up.urlparse(os.environ["DATABASE_URL"])
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": _db.path.lstrip("/"),
        "USER": _db.username or "",
        "PASSWORD": _db.password or "",
        "HOST": _db.hostname or "",
        "PORT": str(_db.port or 5432),
        "OPTIONS": {"options": "-c search_path=staff,public"},
    }
}

DATABASE_ROUTERS = ["config.routers.LegacyRouter"]

# ---------------------------------------------------------------------------
# 7. Static files
# ---------------------------------------------------------------------------
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_STORAGE = "whitenoise.storage.CompressedManifestStaticFilesStorage"

# ---------------------------------------------------------------------------
# 8. Auth
# ---------------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

SESSION_COOKIE_AGE = 86400 * 7  # 1 week

# ---------------------------------------------------------------------------
# 9. Internationalisation
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
