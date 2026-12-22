"""Pruebas de integración HTTP sobre los endpoints iniciales de FastAPI."""

from fastapi.testclient import TestClient

from app.main import create_app


def test_health_and_overview_endpoints() -> None:
    client = TestClient(create_app())

    health_resp = client.get("/api/v1/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "ok"

    overview_resp = client.get("/api/v1/system/overview")
    assert overview_resp.status_code == 200
    payload = overview_resp.json()
    assert payload["cloud_ready"] is True
    assert len(payload["modules"]) == 5
