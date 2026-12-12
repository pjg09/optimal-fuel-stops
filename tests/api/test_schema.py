"""The OpenAPI schema and its docs page work on the installed Django.

drf-spectacular does not declare support for Django 6.1 yet (ADR 0020). These tests are the
evidence that it works, and they will fail if an update breaks it.
"""


def test_schema_describes_the_health_endpoint(client):
    response = client.get("/api/v1/schema", {"format": "json"})

    assert response.status_code == 200
    schema = response.json()
    assert schema["openapi"].startswith("3.")
    health = schema["paths"]["/api/v1/health"]["get"]
    assert set(health["responses"]) == {"200", "503"}


def test_docs_page_renders(client):
    response = client.get("/api/v1/docs")

    assert response.status_code == 200
    assert b"swagger-ui" in response.content


def test_schema_describes_the_route_endpoint_and_its_errors(client):
    schema = client.get("/api/v1/schema", {"format": "json"}).json()

    route = schema["paths"]["/api/v1/route"]["get"]
    assert set(route["responses"]) == {"200", "400", "422", "502", "503", "504"}
    parameters = {p["name"] for p in route["parameters"]}
    assert parameters == {"start", "finish", "start_fuel_gallons", "stop_cost"}
