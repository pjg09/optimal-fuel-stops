# 0005. Routing provider

- Status: Accepted, amended by 0032
- Date: 2026-12-10

## Context

The brief asks for a free routing API, called once per request (two or three is acceptable).
Routes can cross the contiguous US, about 2,800 miles for New York to Los Angeles. The product
is for trucks. Facts checked on 2026-12-09:

- **OSRM public demo** (`router.project-osrm.org`, FOSSGIS `routing.openstreetmap.de`). No key.
  New York to Los Angeles answered in 1.0 s with 2,794 miles and full geometry (165 KB as
  polyline6). Policy: "One request per second max", "No scraping, no heavy usage". Profiles:
  car, bike, foot. No truck profile.
- **OpenRouteService.** Free key required. Hosted limits: 6,000 km maximum for driving
  profiles, 50 waypoints. Whether `driving-hgv` is on the free plan, and the daily quota, were
  not verified.
- **GraphHopper free plan.** "Non-commercial use only", 500 credits per day, 5 locations per
  request.
- **Valhalla public server** (`valhalla1.openstreetmap.de`). Has truck costing, but rejected New
  York to Los Angeles with "Path distance exceeds the max distance limit: 1500000 meters".

## Options considered

1. **OSRM only.** Zero setup for a reviewer, fast, long routes work. Car routing only, no SLA.
2. **OpenRouteService only.** Truck profile (unverified on the free plan). Every reviewer must
   create an account and a key before the first request.
3. **GraphHopper or Valhalla.** Excluded by licence and quota (GraphHopper) or by distance
   limit (Valhalla).
4. **A provider interface with OSRM as default and an optional ORS `driving-hgv` adapter.**
   Works out of the box, and switches to truck routing when `ORS_API_KEY` is set. Two adapters
   to write and test.

## Decision

Option 4. Routing sits behind a small provider interface. OSRM is the default. The ORS adapter
uses `driving-hgv` when a key is configured.

## Consequences

- One external call per uncached request, no key needed to run the project.
- Car routing ignores truck restrictions (weight, height, hazmat). On long interstate trips the
  route is usually the same, but this is a documented limit of the default.
- The public OSRM server has no SLA. Tests use recorded responses and never hit the network.
  A provider failure returns a clear error instead of a stack trace.
- Pending: verify the ORS free quota and `driving-hgv` availability when the adapter is built.
