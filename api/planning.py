"""The route request from start to finish: resolve, route, plan, and build the body (ADR 0012).

The steps themselves live in places, routing and planner. This module only calls them in order,
times each one (ADR 0013) and assembles the response document.
"""

from __future__ import annotations

import time

from api.serializers import coordinate, money, price_text
from places import loading
from places.resolution import ResolvedLocation, resolve
from planner.trip import Line, Trip, plan_trip
from routing.cache import CachedRoute
from routing.providers import route_cache
from stations.arrays import StationArrays, station_arrays


def plan_route(query: dict) -> tuple[dict, dict[str, float]]:
    """The response document for validated parameters, and the time of each step in ms.

    Raises the errors of places, routing and planner, which api.errors maps to responses.
    """
    began = time.perf_counter()
    gazetteer, territory = loading.gazetteer(), loading.territory()
    start = resolve(query["start"], gazetteer, territory)
    finish = resolve(query["finish"], gazetteer, territory)
    resolved = time.perf_counter()

    cache = route_cache()
    route, cached = cache.get((start.lat, start.lon), (finish.lat, finish.lon))
    routed = time.perf_counter()

    arrays = station_arrays()
    trip = plan_trip(
        route.points,
        arrays.lat,
        arrays.lon,
        arrays.width_m,
        arrays.price,
        float(query["start_fuel_gallons"]),
        float(query["stop_cost"]),
    )
    planned = time.perf_counter()

    document = route_document(query, start, finish, route, trip, arrays)
    document["routing"] = {"provider": cache.provider.name, "cached": cached}
    timings = {
        "resolve": (resolved - began) * 1000,
        "route": (routed - resolved) * 1000,
        **trip.timings_ms,
    }
    timings["serialize"] = (time.perf_counter() - planned) * 1000
    document["timings_ms"] = {step: round(ms, 1) for step, ms in timings.items()}
    return document, timings


def route_document(
    query: dict,
    start: ResolvedLocation,
    finish: ResolvedLocation,
    route: CachedRoute,
    trip: Trip,
    arrays: StationArrays,
) -> dict:
    def place(text: str, location: ResolvedLocation) -> dict:
        return {
            "query": text,
            "name": location.label,
            "lat": coordinate(location.lat),
            "lon": coordinate(location.lon),
        }

    def line(item: Line) -> dict:
        station = arrays.stations[item.station]
        return {
            "mile": round(item.mile, 1),
            "gallons": round(float(item.gallons), 2),
            "price_per_gallon": price_text(item.price),
            "cost_usd": money(item.cost),
            "station": {
                "opis_id": station.opis_id,
                "name": station.name,
                "address": station.address,
                "city": station.city,
                "state": station.state,
                "lat": coordinate(station.latitude),
                "lon": coordinate(station.longitude),
                "location_precision": station.location_precision,
            },
        }

    stops = [
        {"number": number, **line(item)} for number, item in enumerate(trip.stops, 1)
    ]
    document = {
        "start": place(query["start"], start),
        "finish": place(query["finish"], finish),
        "summary": {
            "distance_miles": round(trip.distance_miles, 1),
            "duration_hours": round(route.duration_s / 3600, 1),
            "fuel_cost_usd": money(trip.fuel_cost),
            "gallons": round(float(trip.gallons), 2),
            "stops": len(stops),
            "start_fuel_gallons": float(query["start_fuel_gallons"]),
            "stop_cost_usd": money(query["stop_cost"]),
        },
        "start_allowance": line(trip.start_allowance) if trip.start_allowance else None,
        "stops": stops,
    }
    document["map"] = feature_collection(document, route)
    return document


def feature_collection(document: dict, route: CachedRoute) -> dict:
    """The route, its stops, start and finish as GeoJSON, for any map library."""
    line = [
        [coordinate(lon), coordinate(lat)] for lat, lon in route.points[route.display]
    ]
    features = [
        {
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": line},
            "properties": {
                "kind": "route",
                "distance_miles": document["summary"]["distance_miles"],
            },
        }
    ]
    for kind in ("start", "finish"):
        place = document[kind]
        features.append(
            point([place["lon"], place["lat"]], kind=kind, name=place["name"])
        )
    for stop in document["stops"]:
        station = stop["station"]
        features.append(
            point(
                [station["lon"], station["lat"]],
                kind="stop",
                number=stop["number"],
                name=station["name"],
                address=f"{station['address']}, {station['city']}, {station['state']}",
                mile=stop["mile"],
                gallons=stop["gallons"],
                price_per_gallon=stop["price_per_gallon"],
                cost_usd=stop["cost_usd"],
                location_precision=station["location_precision"],
            )
        )
    return {"type": "FeatureCollection", "features": features}


def point(coordinates: list[float], **properties) -> dict:
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": coordinates},
        "properties": properties,
    }


def server_timing(timings: dict[str, float]) -> str:
    """The Server-Timing header: one metric per step, in milliseconds."""
    return ", ".join(f"{step};dur={ms:.1f}" for step, ms in timings.items())
