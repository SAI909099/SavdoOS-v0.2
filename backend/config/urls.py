"""URL configuration for SavdoOS.

Public by design: /health, /api/schema, /api/docs.
Everything under /api/v1/ requires a JWT unless the view says otherwise.
"""

from django.conf import settings
from django.contrib import admin
from django.http import HttpRequest, HttpResponseBase
from django.urls import include, path, re_path
from django.views.static import serve as static_serve
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from core.views import HealthView


def serve_media(request: HttpRequest, path: str) -> HttpResponseBase:
    """Serve uploaded product images in every environment.

    Product images are intentionally public because browser image requests cannot
    attach the API bearer token. Django reads MEDIA_ROOT at request time, which
    keeps deployment storage settings and test overrides effective.
    """
    return static_serve(request, path, document_root=str(settings.MEDIA_ROOT))


urlpatterns = [
    path("health", HealthView.as_view(), name="health"),
    path("api/v1/auth/", include("telegram_auth.urls")),
    path("api/v1/", include("accounts.urls")),
    path("api/v1/", include("shops.urls")),
    path("api/v1/", include("catalog.urls")),
    path("api/v1/", include("inventory.urls")),
    path("api/v1/", include("customers.urls")),
    path("api/v1/", include("sales.urls")),
    path("api/v1/", include("analytics.urls")),
    path("api/v1/", include("notifications.urls")),
    # Must stay last: unmatched API paths answer with JSON, so the frontend never
    # has to parse an HTML error page (docs/API.md §2).
    path("api/v1/", include("core.urls")),
    path("api/schema", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
    path("admin/", admin.site.urls),
    re_path(r"^media/(?P<path>.*)$", serve_media, name="media"),
]
