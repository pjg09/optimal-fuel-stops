"""The parameters and the body of the route endpoints (ADR 0012, ADR 0030).

Money is a string with two decimals, prices keep the decimals of the price list, miles have one
decimal and gallons two. Coordinates have five decimals (about 1 m). Map coordinates are
[longitude, latitude], as GeoJSON requires; everywhere else they are named `lat` and `lon`.
"""

from __future__ import annotations

from decimal import Decimal

from rest_framework import serializers

from planner.refuelling import DEFAULT_STOP_COST
from planner.vehicle import TANK_GALLONS

COORDINATE_DECIMALS = 5


class RouteQuerySerializer(serializers.Serializer):
    start = serializers.CharField(
        max_length=100, help_text="'City, ST' or 'lat,lon', for example 'Dallas, TX'."
    )
    finish = serializers.CharField(
        max_length=100, help_text="'City, ST' or 'lat,lon', for example '29.76,-95.37'."
    )
    start_fuel_gallons = serializers.DecimalField(
        max_digits=6,
        decimal_places=3,
        min_value=Decimal(0),
        max_value=Decimal(TANK_GALLONS),
        default=Decimal(0),
        help_text="Fuel in the tank at the start, 0 to 50 gallons.",
    )
    stop_cost = serializers.DecimalField(
        max_digits=7,
        decimal_places=2,
        min_value=Decimal(0),
        max_value=Decimal(1000),
        default=Decimal(str(DEFAULT_STOP_COST)),
        help_text=(
            "USD each stop is worth avoiding, besides its fuel. 0 gives the cheapest fuel "
            "whatever the number of stops."
        ),
    )


class PlaceSerializer(serializers.Serializer):
    query = serializers.CharField()
    name = serializers.CharField()
    lat = serializers.FloatField()
    lon = serializers.FloatField()


class SummarySerializer(serializers.Serializer):
    distance_miles = serializers.FloatField()
    duration_hours = serializers.FloatField(
        help_text="As the routing service estimates it."
    )
    fuel_cost_usd = serializers.CharField()
    gallons = serializers.FloatField()
    stops = serializers.IntegerField()
    start_fuel_gallons = serializers.FloatField()
    stop_cost_usd = serializers.CharField()


class StationSerializer(serializers.Serializer):
    opis_id = serializers.IntegerField()
    name = serializers.CharField()
    address = serializers.CharField()
    city = serializers.CharField()
    state = serializers.CharField()
    lat = serializers.FloatField()
    lon = serializers.FloatField()
    location_precision = serializers.ChoiceField(
        choices=["exit", "intersection", "city"]
    )


class LineSerializer(serializers.Serializer):
    mile = serializers.FloatField()
    gallons = serializers.FloatField()
    price_per_gallon = serializers.CharField()
    cost_usd = serializers.CharField()
    station = StationSerializer()


class StopSerializer(serializers.Serializer):
    number = (
        serializers.IntegerField()
    )  # first, so a reader sees the order of stops at once
    mile = serializers.FloatField()
    gallons = serializers.FloatField()
    price_per_gallon = serializers.CharField()
    cost_usd = serializers.CharField()
    station = StationSerializer()


class RoutingSerializer(serializers.Serializer):
    provider = serializers.CharField()
    cached = serializers.BooleanField()


class RouteSerializer(serializers.Serializer):
    start = PlaceSerializer()
    finish = PlaceSerializer()
    summary = SummarySerializer()
    start_allowance = LineSerializer(
        allow_null=True,
        help_text="Fuel assumed in the tank to reach the first station, billed at its price.",
    )
    stops = StopSerializer(many=True)
    map = serializers.JSONField(
        help_text="GeoJSON FeatureCollection: route, stops, start, finish."
    )
    timings_ms = serializers.DictField(child=serializers.FloatField())
    routing = RoutingSerializer()


class ErrorDetailSerializer(serializers.Serializer):
    code = serializers.CharField()
    message = serializers.CharField()


class ErrorSerializer(serializers.Serializer):
    error = ErrorDetailSerializer()


def money(amount: Decimal) -> str:
    return f"{amount:.2f}"


def price_text(price: Decimal) -> str:
    """The price as the list gives it, without trailing zeros but with at least two decimals."""
    text = f"{price.normalize():f}"
    whole, _, decimals = text.partition(".")
    return f"{whole}.{decimals.ljust(2, '0')}"


def coordinate(value: float) -> float:
    return round(float(value), COORDINATE_DECIMALS)
