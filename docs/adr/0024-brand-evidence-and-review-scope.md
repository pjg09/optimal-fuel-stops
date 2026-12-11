# 0024. Brand evidence settles conflicting tiers, and the scope of manual review

- Status: Accepted
- Date: 2026-12-11
- Amends: [0004](0004-tiered-station-geolocation.md) (verification layers 2 and 3) and
  [0023](0023-geolocation-sources-and-outputs.md) (decision rules, audit records)

## Context

The full run of 2026-12-10 ([report](../geolocation.md)) flagged 868 stations.
[0004](0004-tiered-station-geolocation.md) asks for a manual review of every one of them
(layer 2) and a manual audit of about 50 random stations per precise tier (layer 3). At about a
minute per station, layer 2 alone is some 14 hours. On 2026-12-11 the author decided not to do
either by hand.

Most flags do not change a station's point (no fuel station nearby, a different exit letter).
The ones that do are two:

- **Tiers that disagree**: exit and intersection more than 1.5 km apart, 84 stations. A fuel
  station of the station's brand in OSM lies within 1.5 km of the exit point only in 27 of them,
  of the intersection point only in 6, of both in 4, of neither in 47.
- **Shared stretches**: 313 stations whose intersection was dropped because the two roads share
  a stretch, which the pilot found off by up to 33 km. In 86 of them a fuel station of the brand
  lies within 1.5 km of the intersection point.

22 stations had no city point at all, mostly because of postal names (Pryor is Pryor Creek, OK)
or several places with the same name in one state.

A brand match is weak evidence when it is missing (OSM leaves many fuel stations unnamed), but
strong when present: a Pilot within 1.5 km of a point named "PILOT TRAVEL CENTER" puts the point
at the right place.

## Options considered

1. **Manual review of all 868 and a manual audit, as 0004 says.** The only independent
   measure of accuracy. About 15 hours of the author's time.
2. **Claude writes overrides from the evidence.** Fast, but it hides a rule inside a data file,
   and it would present an algorithm's output as review.
3. **Put the brand evidence rule in code, resolve the 22 stations without a point by hand, and
   report evidence instead of an audited accuracy.** Reproducible and tested. No independent
   measure of accuracy.

## Decision

Option 3.

- **Rule.** A tier's point that a fuel station of the brand confirms (within 1.5 km) is kept
  where it would otherwise be dropped: an intersection on a shared stretch, or the one point of
  two disagreeing tiers that is confirmed. When both or neither are confirmed, both are dropped
  as before. The flags `brand_confirms_exit` and `brand_confirms_intersection` record it.
- **Layer 2.** The 22 stations without a city point are resolved in
  `data/geolocation/overrides.csv` by Claude, each with a reason that starts with
  "agent review": a candidate place is accepted only when it is the one that reaches the road of
  the address, or when every candidate gives the same point. The other flagged stations are not
  reviewed by a person. Their flags stay in `data/geolocation/review.csv` as information.
- **Layer 3.** No manual audit. The README reports, per precise tier, how many points have any
  OSM fuel station and a fuel station of the brand within 1.5 km, and says that this is evidence
  of plausibility, not a measured accuracy. The audit sample, `audit.csv` and the confidence
  interval are removed.

## Consequences

- Measured on 2026-12-11 after the change: 3,342 stations at their exit, 763 at an intersection,
  2,521 at their city, none without a point. The rule kept 27 exits and 98 intersections.
- Of the exit points, 95.9% have a fuel station within 1.5 km and 43.4% one of the brand. Of the
  intersection points, 88.8% and 43.1%.
- There is no measured accuracy with a confidence interval, and nothing in the repository may
  claim one or call this review manual.
- 229 shared-stretch stations and 53 disagreeing ones stay at their city, with its wider
  corridor ([0009](0009-route-corridor-and-linear-referencing.md)).
- A manual review or audit can still be added later through `overrides.csv`, which the command
  applies on every rebuild.
