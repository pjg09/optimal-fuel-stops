"""Root URL configuration. API paths have no trailing slash (ADR 0012)."""

from django.urls import path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from api.views import HealthView, RouteMapView, RouteView

urlpatterns = [
    path("api/v1/health", HealthView.as_view(), name="health"),
    path("api/v1/route", RouteView.as_view(), name="route"),
    path("api/v1/route/map", RouteMapView.as_view(), name="route-map"),
    path("api/v1/schema", SpectacularAPIView.as_view(), name="schema"),
    path("api/v1/docs", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
]
