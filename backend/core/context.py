"""Request-scoped context shared by logging and error responses.

A plain contextvar keeps the request id available in Celery-free synchronous code
without threading a parameter through every function.
"""

import uuid
from contextvars import ContextVar

_request_id: ContextVar[str] = ContextVar("request_id", default="-")


def set_request_id(value: str | None = None) -> str:
    rid = value or f"req_{uuid.uuid4().hex[:20]}"
    _request_id.set(rid)
    return rid


def get_request_id() -> str:
    return _request_id.get()
