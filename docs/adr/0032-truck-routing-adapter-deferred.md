# 0032. Truck routing adapter deferred

- Status: Accepted
- Date: 2026-12-12
- Amends: [0005](0005-routing-provider.md) (the OpenRouteService `driving-hgv` adapter)

## Context

[0005](0005-routing-provider.md) chose OSRM as the default provider and an optional
OpenRouteService adapter with the truck profile `driving-hgv`, used when a key is configured. It
left the free quota and the availability of `driving-hgv` to verify. The provider interface
exists ([0026](0026-osrm-adapter.md)), so an adapter is a new module with its own recorded
responses, and recording them needs a key. Checked on 2026-12-11 and 2026-12-12:

- The OpenRouteService plans page lists the free Standard plan at 2,000 directions requests a
  day and 40 a minute. It does not say whether `driving-hgv` is included.
- openrouteservice.org now redirects to heigit.org. Its post "Changes in the openrouteservice
  universe" (October 22, 2026) says the deprecated API URL `api.openrouteservice.org` was
  switched off in the week of November 16, 2026, in favour of "the new HeiGIT API URL", which the
  post does not give. The new web client no longer offers the goods truck profile; the post says
  most routing options remain in the API, without naming the truck profile.
- The sign-up page linked as "Public API", `account.heigit.org/signup`, did not load on
  2026-12-12, in the author's browser or in Claude's: only a loading indicator.

## Options considered

1. **Build the adapter now, against the documented API.** Without a key there are no recorded
   responses, so the adapter could not be tested as every other module is
   ([0014](0014-testing-strategy-and-ci.md)), and the base URL itself is uncertain.
2. **Defer the adapter, keep the provider interface.** The API ships with car routing only, as
   the README already states, and the adapter becomes future work once the service is stable and
   a key can be created.

## Decision

Option 2. OSRM stays the only provider. Adding a truck profile later is a new adapter behind the
existing interface, with its own fixtures, and needs no change elsewhere.

## Consequences

- Routes ignore truck restrictions (weight, height, hazmat), a limit listed in the README.
- No reviewer needs a key, and nothing in the repository depends on a service in migration.
- Pending: once the sign-up works, create a free key, check whether `driving-hgv` is in the free
  plan and which base URL serves it, and record one route.
