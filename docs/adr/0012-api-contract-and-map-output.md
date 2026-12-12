# 0012. API contract and map output

- Status: Accepted, amended by 0030
- Date: 2026-12-10

## Context

The brief asks to "return a map of the route" with the fuel stops and the total cost. A map can
be data for a client or something a person looks at. The demo is recorded with Postman or a
similar tool.

## Options considered

1. **GeoJSON only.** Standard and machine-friendly (Leaflet, Mapbox, geojson.io read it). A
   person needs another tool to see it.
2. **HTML page only.** Visual, useless to a client application.
3. **Static image.** Needs another external service (more calls), and it is the least useful.
4. **GeoJSON in the JSON response plus an HTML endpoint with Leaflet.** The HTML endpoint draws
   the same result, taken from the route cache, so it makes no extra external call.

## Decision

Option 4.

- `GET /api/v1/route?start=...&finish=...` (optional `start_fuel_gallons`) returns JSON: the
  summary (distance, gallons, total cost), the ordered stops (station, mile, gallons, price,
  cost, location precision) and a GeoJSON `FeatureCollection` with the route and the stops.
- `GET /api/v1/route/map?...` with the same parameters returns an HTML page with Leaflet.
- Money is computed with `Decimal` and serialized as a string with two decimals. Gallons are
  rounded only when serialized.

GET is used because the request has no side effects, can be cached, and opens directly in a
browser.

## Consequences

- A client gets everything in one call. A person gets a map in one click.
- The browser loads map tiles from OpenStreetMap. Requires attribution on the page and respect
  for the tile usage policy. These tile requests come from the viewer's browser, not from the
  API.
- Pending: exact field names, fixed when the serializers are written.
