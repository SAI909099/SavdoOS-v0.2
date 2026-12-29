from django.urls import path

from core.views import HealthView, api_not_found

app_name = "core"

urlpatterns = [
    path("health", HealthView.as_view(), name="health"),
    # Must stay last: unmatched API paths answer with JSON, so the frontend never
    # has to parse an HTML error page (docs/API.md §2).
    path("<path:rest>", api_not_found, name="api-not-found"),
]
