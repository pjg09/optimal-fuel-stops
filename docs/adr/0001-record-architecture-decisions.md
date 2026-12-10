# 0001. Record architecture decisions

- Status: Accepted
- Date: 2026-12-10

## Context

The brief fixes the inputs (start and finish in the USA, a fuel price list), the vehicle
(500 miles of range, 10 miles per gallon) and the outputs (a route map, the fuel stops, the
total cost). It leaves open almost everything that determines whether the answer is right:
where the stations are (the price list has no coordinates), how much fuel the truck starts
with, how far from the route a station may be, which free routing API to use, and what
"optimal" means. A reader who only sees the code cannot tell which of these were deliberate
choices and which were accidents.

## Options considered

1. **A "Design decisions" section in the README only.** Cheap and visible. Grows into a wall
   of text, and loses the options that were rejected and why.
2. **A single design document.** Better structure, but every change rewrites history and
   there is no record of what was decided when.
3. **Architecture Decision Records (Nygard style, numbered, immutable once accepted).** One
   short file per decision with context, options, decision and consequences. Costs the
   discipline of writing each one before implementing it.

## Decision

Use ADRs in `docs/adr/`, following the rules and template in [the index](README.md). The
README keeps a short table of the key decisions that links to each ADR.

## Consequences

- Every non-obvious behaviour of the API can be traced to a written reason.
- The reader gets a two-level view: the README table for a quick scan, the ADR for depth.
- Writing an ADR before the code slows the start of each feature slightly.
