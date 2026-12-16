import os
from .base import *  # noqa: F401, F403

DEBUG = True

SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY",
    "django-insecure-dev-key-not-for-production-use-replace-before-deploy",
)

ALLOWED_HOSTS = ["localhost", "127.0.0.1", "0.0.0.0", "testserver"]

# Emails go to console in dev
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
