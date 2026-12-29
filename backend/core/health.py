"""Liveness/readiness checks.

Design rule: a Redis outage must never make the POS unusable, so each dependency is
reported separately and the endpoint distinguishes "app down" from "a dependency is sick".
"""

import logging
import time
from collections.abc import Callable
from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.db import connection

logger = logging.getLogger(__name__)

Check = Callable[[], dict[str, Any]]


def check_database() -> dict[str, Any]:
    started = time.perf_counter()
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        cursor.fetchone()
    return {"ok": True, "latency_ms": round((time.perf_counter() - started) * 1000, 2)}


def check_cache() -> dict[str, Any]:
    started = time.perf_counter()
    cache.set("health:probe", "1", timeout=5)
    value = cache.get("health:probe")
    if value != "1":
        raise RuntimeError("cache round-trip failed")
    return {"ok": True, "latency_ms": round((time.perf_counter() - started) * 1000, 2)}


HEALTH_CHECKS: dict[str, Check] = {
    "database": check_database,
    "cache": check_cache,
}


def run_checks(checks: dict[str, Check] | None = None) -> tuple[dict[str, Any], bool]:
    """Run every check; never raise. Returns (results, all_ok)."""
    registry = HEALTH_CHECKS if checks is None else checks
    results: dict[str, Any] = {}
    all_ok = True

    for name, fn in registry.items():
        try:
            results[name] = fn()
        except Exception:  # health probes must never explode
            logger.exception("health check failed", extra={"check": name})
            results[name] = {"ok": False, "error": "unavailable"}
            all_ok = False

    return results, all_ok


def payload() -> tuple[dict[str, Any], bool]:
    results, ok = run_checks()
    body = {
        "status": "ok" if ok else "degraded",
        "version": settings.APP_VERSION,
        "checks": results,
    }
    return body, ok
