"""Structured-ish logging helpers.

Format contract: one line per event, always carrying ``request_id`` so a support
conversation can start from a single id. Never log tokens, initData or phone numbers.
"""

import logging

from core.context import get_request_id


class RequestIDFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = get_request_id()
        return True


class RequestIDFormatter(logging.Formatter):
    pass
