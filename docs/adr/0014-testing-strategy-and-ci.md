# 0014. Testing strategy and CI

- Status: Accepted
- Date: 2026-12-10

## Context

The project's central claim is that the fuel plan is optimal, and that claim needs evidence.
The routing provider is a public server without an SLA, so tests cannot depend on it.

## Options considered

1. **Example-based unit tests only.** Easy, but a handful of examples does not show
   optimality.
2. **Layered suite.** Property-based tests for the algorithm, unit tests for parsing and
   geometry, integration tests for the API with recorded provider responses, all run in CI on
   every push.

## Decision

Option 2.

- pytest with pytest-django.
- Hypothesis: on random small instances, the algorithm's cost equals brute force or dynamic
  programming, and is never higher than the greedy baseline.
- Integration tests call the real endpoints with recorded routing responses. No test touches
  the network.
- Ruff for lint and format.
- GitHub Actions runs the whole suite (unit, property-based, integration) and lint on every
  push and pull request, in the same runtime as [0015](0015-persistence-and-runtime.md).
- Coverage is reported.

## Consequences

- Optimality is checked on every CI run, not asserted in prose.
- Recorded responses can drift from the live API. A separate, manually triggered smoke test
  checks the live provider.
- Pending: an automated release workflow (likely Conventional Commits with semantic versioning),
  recorded in its own ADR when it is designed.
