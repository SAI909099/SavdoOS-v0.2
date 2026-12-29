"""Attaches a request id to every request and echoes it back.

The id travels to logs, to error envelopes and to the ``X-Request-ID`` response
header, so a user report maps to exactly one trace.
"""

from collections.abc import Callable

from django.http import HttpRequest, HttpResponse

from core.context import set_request_id


class RequestIDMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        rid = set_request_id(request.headers.get("X-Request-ID"))
        response = self.get_response(request)
        response["X-Request-ID"] = rid
        return response
