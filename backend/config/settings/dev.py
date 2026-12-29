"""Development settings — local Docker or native services."""

from .base import *  # noqa: F403
from .base import env

DEBUG = env.bool("DEBUG", default=True)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1", "0.0.0.0"])

INTERNAL_IPS = ["127.0.0.1"]

# Console email so nothing leaves the machine.
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
