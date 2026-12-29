"""Production settings. Anything insecure here is a bug, not a preference."""

from .base import *  # noqa: F403
from .base import env

DEBUG = False
# Never expose the local passwordless sign-in shortcut in production.
DEV_LOGIN_ENABLED = False

ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=[])

if not ALLOWED_HOSTS:
    raise RuntimeError("ALLOWED_HOSTS must be set in production")

if SECRET_KEY.startswith("insecure-"):  # noqa: F405
    raise RuntimeError("SECRET_KEY must be set in production")

# --- HTTPS ------------------------------------------------------------------

SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=31536000)
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# --- Static / media ---------------------------------------------------------

STATICFILES_STORAGE = "django.contrib.staticfiles.storage.ManifestStaticFilesStorage"

# --- Logging ----------------------------------------------------------------

LOGGING["root"]["level"] = env("LOG_LEVEL", default="INFO")  # noqa: F405
