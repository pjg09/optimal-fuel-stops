# 0006. Origin and destination resolution

- Status: Accepted, amended by 0025
- Date: 2026-12-10

## Context

The brief says "start and finish location", without a format, and asks for one external call
per request, two or three at most. Routing already takes one ([0005](0005-routing-provider.md)).
Free-text geocoding at request time would add two more, and Nominatim allows one request per
second.

## Options considered

1. **Coordinates only.** No extra calls. Awkward to use and to demo.
2. **Live geocoding of free text (Nominatim).** Friendly input. Three external calls per
   request, subject to a one per second limit shared by every user.
3. **Resolve `City, ST` against a local gazetteer, and also accept `lat,lon`.** A public domain
   list of US places (the US Census Gazetteer) is loaded at startup. No extra calls. Input is
   limited to known place names with a state.

## Decision

Option 3. `start` and `finish` accept either `City, ST` (resolved locally) or `lat,lon`. Both
points must fall inside the contiguous United States.

## Consequences

- Exactly one external call per uncached request, zero when the route is cached.
- Requiring the state removes most ambiguity ("Springfield, IL" against "Springfield, MO").
- Street addresses and landmarks are not supported. Coordinates cover those cases.
- Alaska and Hawaii are rejected: the price list has no stations there, and Alaska is only
  reachable by road through Canada, whose stations are excluded ([0003](0003-station-dataset-normalization.md)).
- Pending: pick the exact gazetteer file and check its licence and size.
