# 0002. Django 6.1 and Django REST Framework

- Status: Accepted
- Date: 2026-12-10

## Context

The brief requires the latest stable Django. On 2026-12-09 PyPI listed Django 6.1.4,
uploaded on 2026-12-02, with `requires_python >= 3.12` (verified against
`https://pypi.org/pypi/Django/json`).

The API needs input validation (place names, coordinates, optional fuel parameters), JSON
responses with exact money values, consistent error bodies and machine-readable
documentation that a reviewer can try from a browser or Postman.

## Options considered

1. **Plain Django views with `JsonResponse`.** No extra dependency. Validation, error format
   and API documentation are all hand-written.
2. **Django REST Framework with drf-spectacular.** Serializers validate input and shape
   output, exception handling is uniform, and drf-spectacular generates an OpenAPI schema
   with Swagger UI. Two extra dependencies, and both must support Django 6.1.
3. **Django Ninja.** Pydantic-based validation and OpenAPI out of the box, fast to write. Less
   common in Django shops than DRF, so it says less about day-to-day Django work.

## Decision

Django 6.1 (latest patch at setup time) with Django REST Framework and drf-spectacular.

## Consequences

- Input validation and error bodies come from one well-known mechanism.
- The OpenAPI schema doubles as API documentation and as a Postman import.
- Pending: confirm that the current DRF and drf-spectacular releases declare support for
  Django 6.1 before pinning them. Not verified yet.
- The Python version is fixed together with the runtime decision ([0015](0015-persistence-and-runtime.md)).
