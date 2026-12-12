# Architecture Decision Records

Each significant decision in this project is recorded as an ADR: the context that forced the
choice, the options that were considered with their real cost, the decision, and what it costs
us. The brief leaves many things open (starting fuel, what "along the route" means, which free
routing API to use), and the answer to each one changes the result. These records are where
those answers and their trade-offs live.

## Rules

1. One file per decision, named `NNNN-short-title-in-kebab-case.md` (four digits, ASCII).
2. Every ADR follows [the template](template.md) and fits on roughly one page.
3. At least two real options, each with its cost. A strawman option does not count.
4. A new ADR starts as `Proposed`. Only the project author moves it to `Accepted`.
5. An `Accepted` ADR is not edited. If the decision changes, a new ADR supersedes it and the
   old one only gets its status line changed to `Superseded by NNNN`. If only part of it
   changes, the new ADR amends it and the old status line becomes `Accepted, amended by NNNN`.
6. Facts are verified before they are written down, with the date of the check. Anything not
   verified is marked as such.

## Index

| ADR | Title | Status |
|---|---|---|
| [0001](0001-record-architecture-decisions.md) | Record architecture decisions | Accepted |
| [0002](0002-django-and-django-rest-framework.md) | Django 6.1 and Django REST Framework | Accepted |
| [0003](0003-station-dataset-normalization.md) | Station dataset normalization | Accepted |
| [0004](0004-tiered-station-geolocation.md) | Tiered station geolocation | Accepted, amended by 0023 and 0024 |
| [0005](0005-routing-provider.md) | Routing provider | Accepted, amended by 0032 |
| [0006](0006-origin-and-destination-resolution.md) | Origin and destination resolution | Accepted, amended by 0025 |
| [0007](0007-optimal-refuelling-algorithm.md) | Optimal refuelling algorithm | Accepted, amended by 0028 and 0029 |
| [0008](0008-initial-fuel.md) | Initial fuel in the tank | Accepted, amended by 0028 |
| [0009](0009-route-corridor-and-linear-referencing.md) | Route corridor and linear referencing | Accepted, amended by 0027 and 0031 |
| [0010](0010-in-memory-spatial-filtering.md) | In-memory spatial filtering | Accepted, amended by 0027 |
| [0011](0011-unreachable-segments-and-errors.md) | Unreachable segments and error responses | Accepted, amended by 0026 and 0030 |
| [0012](0012-api-contract-and-map-output.md) | API contract and map output | Accepted, amended by 0030 |
| [0013](0013-caching-and-latency-measurement.md) | Caching and latency measurement | Accepted, amended by 0031 |
| [0014](0014-testing-strategy-and-ci.md) | Testing strategy and CI | Accepted |
| [0015](0015-persistence-and-runtime.md) | Persistence and runtime environment | Accepted, amended by 0020 |
| [0016](0016-release-automation.md) | Release automation with semantic-release and Conventional Commits | Accepted, amended by 0018 |
| [0017](0017-ci-gates-every-release.md) | CI gates every release, with the same test command as local development | Accepted |
| [0018](0018-style-commit-type.md) | Add the `style` commit type | Accepted |
| [0019](0019-test-coverage-policy.md) | Test coverage policy | Accepted |
| [0020](0020-project-layout-and-runtime.md) | Project layout and runtime versions | Accepted |
| [0021](0021-release-tooling-tested-in-ci.md) | Release tooling is tested in CI | Accepted |
| [0022](0022-station-storage-and-loading.md) | Station storage and loading | Accepted |
| [0023](0023-geolocation-sources-and-outputs.md) | Geolocation sources, outputs and review records | Accepted, amended by 0024 |
| [0024](0024-brand-evidence-and-review-scope.md) | Brand evidence settles conflicting tiers, and the scope of manual review | Accepted |
| [0025](0025-place-resolution-rules.md) | Place resolution rules | Accepted |
| [0026](0026-osrm-adapter.md) | OSRM adapter | Accepted |
| [0027](0027-corridor-parameters.md) | Corridor parameters and station arrays | Accepted |
| [0028](0028-refuelling-model-details.md) | Refuelling model details | Accepted, amended by 0029 |
| [0029](0029-cost-per-stop.md) | A cost per stop | Accepted |
| [0030](0030-route-response-contract.md) | Route request and response contract | Accepted |
| [0031](0031-route-cache-pace-and-geometry.md) | Route cache, pace of calls and returned geometry | Accepted |
| [0032](0032-truck-routing-adapter-deferred.md) | Truck routing adapter deferred | Accepted |
