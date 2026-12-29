"""Celery application. Tasks live in each app's ``tasks.py``.

Nothing business-critical runs here directly: business events are written to the
notifications outbox inside the request transaction, and workers only deliver them
(see docs/ARCHITECTURE.md §7).
"""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")

app = Celery("savdoos")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
