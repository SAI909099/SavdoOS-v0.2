"""Settings used by pytest and CI.

Deterministic, fast, and never touches external services unless a test asks for it.
"""

from .base import *  # noqa: F403

DEBUG = False
SECRET_KEY = "test-only-secret-key-that-is-long-enough-for-hs256"

# Fast hashing: tests create users by the dozen.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# In-memory cache so tests do not need Redis.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

# Tests never talk to Telegram; this token only signs synthetic initData.
TELEGRAM_BOT_TOKEN = "123456:TEST-TOKEN"
CUSTOMER_BOT_TOKEN = ""
CUSTOMER_BOT_USERNAME = ""
SUPPORT_TELEGRAM_URL = ""
SUPPORT_TELEGRAM_BUTTON_TEXT = "💬 Bog'lanish"

# The local browser-login shortcut is opt-in per test via override_settings.
DEV_LOGIN_ENABLED = False
