# 0026. OSRM adapter

- Status: Proposed
- Date: 2026-12-11
- Amends: [0011](0011-unreachable-segments-and-errors.md) (status of a route that does not exist)

## Context

[0005](0005-routing-provider.md) puts routing behind a provider interface with OSRM as the
default, and [0014](0014-testing-strategy-and-ci.md) keeps the network out of the tests. Neither
says how the geometry is transferred, how long to wait, how failures map to responses, or how the
recorded responses are made. Facts measured on 2026-12-11:

- A synthetic route of 40,000 points takes 211 KB as `polyline6` and decodes in 36 ms in pure
  Python. As GeoJSON it takes 975 KB and parses in 14 ms.
- Three recorded routes from `router.project-osrm.org`, which answered with gzip:

  | Route | Points | Miles (OSRM) | Bytes received | Time |
  |---|---|---|---|---|
  | New York, NY to Los Angeles, CA | 35,368 | 2,810.5 | 120,589 | 1.13 s |
  | Chicago, IL to Dallas, TX | 9,752 | 961.5 | 33,644 | 0.67 s |
  | Dallas, TX to Houston, TX | 2,386 | 238.3 | 8,771 | 0.57 s |

  Decoding the coast-to-coast response takes 27 ms. The length of each geometry, summed with
  haversine, is within 0.2% of the distance OSRM reports.
- OSRM answers a route that does not exist with HTTP 400 and `"code": "NoRoute"`, and a point it
  cannot snap to a road with `"NoSegment"`. [0011](0011-unreachable-segments-and-errors.md) has
  no row for either.

## Options considered

**Geometry format**

1. **GeoJSON.** No decoder to write. About 4.6 times more bytes before compression.
2. **`polyline6`.** About 20 lines of decoder, tested against the reference example and by a
   round-trip property. Precision 0.1 m.

**HTTP client**

1. **`requests` or `httpx`.** Familiar, one more dependency for a single GET.
2. **`urllib` from the standard library**, with gzip handled by hand (three lines).

**A route that does not exist**

1. **502**, like any provider failure. Misleading: the provider worked.
2. **422**, like a plan that cannot be made. The input is valid, the trip is impossible.

## Decision

- `polyline6`, `overview=full`, no steps, no alternatives. `Accept-Encoding: gzip`.
- `urllib`, with a 10 s timeout for connecting and for each read: about nine times the slowest
  measured answer, and well under gunicorn's 30 s worker timeout.
- Errors: `NoRoute` and `NoSegment` give 422. A timeout gives 504. Anything else (unreachable
  server, an HTTP error without a JSON body, an unknown code, broken data) gives 502 with the
  HTTP status in the message.
- Fixtures: `make record-routes` resolves each named route through the Gazetteer, calls the
  public server once per route with at least 1 s between calls and the User-Agent
  `optimal-fuel-stops/0.2.0 (route fixture recording)`, and saves the response with its URL,
  date, status, size and time in `tests/fixtures/osrm/`. Error answers in the tests are written
  by hand in OSRM's documented format.
- A guard in `tests/conftest.py` makes any Python socket connection fail during the tests.

## Consequences

- A coast-to-coast request receives about 120 KB and spends about 27 ms decoding it.
- No HTTP library to keep up to date.
- The fixtures are real answers, reproducible by a command, but OSRM's map data moves on: a
  re-recording can change distances slightly and the tests that pin them.
- The live behaviour of the server (rate limiting, outages) is only checked by the smoke test of
  M4, outside `make test`.
