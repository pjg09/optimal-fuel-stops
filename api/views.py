from django.db import DatabaseError, connection
from django.shortcuts import render
from django.views import View
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from api.errors import ApiError, from_exception, invalid_parameters
from api.planning import plan_route, server_timing
from api.serializers import ErrorSerializer, RouteQuerySerializer, RouteSerializer
from places.errors import LocationError
from planner.refuelling import NoFeasiblePlan
from routing.provider import RoutingError


class HealthSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["ok", "degraded"])
    database = serializers.ChoiceField(choices=["ok", "unavailable"])


class HealthView(APIView):
    """Report whether the API is up and can reach its database."""

    @extend_schema(responses={200: HealthSerializer, 503: HealthSerializer})
    def get(self, request: Request) -> Response:
        try:
            connection.ensure_connection()
        except DatabaseError:
            body = {"status": "degraded", "database": "unavailable"}
            return Response(body, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response({"status": "ok", "database": "ok"})


def planned(query_params) -> tuple[dict, dict] | ApiError:
    """The route document and step timings for the query, or the error to answer with."""
    query = RouteQuerySerializer(data=query_params)
    if not query.is_valid():
        return invalid_parameters(query.errors)
    try:
        return plan_route(query.validated_data)
    except (LocationError, NoFeasiblePlan, RoutingError) as error:
        return from_exception(error)


def error_description(text: str) -> OpenApiResponse:
    return OpenApiResponse(ErrorSerializer, description=text)


class RouteView(APIView):
    """The route between two places, the cheapest fuel stops along it and their total cost."""

    @extend_schema(
        parameters=[RouteQuerySerializer],
        responses={
            200: RouteSerializer,
            400: error_description(
                "Invalid parameters, or a place that cannot be used."
            ),
            422: error_description("No road route, or a stretch longer than a tank."),
            502: error_description("The routing service failed."),
            503: error_description(
                "The routing service is busy; retry after a second."
            ),
            504: error_description("The routing service did not answer in time."),
        },
    )
    def get(self, request: Request) -> Response:
        outcome = planned(request.query_params)
        if isinstance(outcome, ApiError):
            return Response(
                outcome.body(), status=outcome.status, headers=outcome.headers
            )
        document, timings = outcome
        response = Response(RouteSerializer(document).data)
        response["Server-Timing"] = server_timing(timings)
        return response


class RouteMapView(View):
    """The same route drawn on a map with Leaflet and OpenStreetMap tiles (ADR 0012)."""

    def get(self, request):
        outcome = planned(request.GET)
        if isinstance(outcome, ApiError):
            context = {"error": outcome.body()["error"]}
            return render(request, "api/route_map.html", context, status=outcome.status)
        document, timings = outcome
        response = render(request, "api/route_map.html", {"route": document})
        response["Server-Timing"] = server_timing(timings)
        # OpenStreetMap's tile servers refuse requests without a Referer. Django's default policy,
        # same-origin, sends none to them; this one sends the page's origin only.
        response["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response
