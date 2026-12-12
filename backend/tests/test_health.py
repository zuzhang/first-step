from fastapi.testclient import TestClient

from first_step.main import app

client = TestClient(app)


def test_health_ok(tmp_path, monkeypatch):
    monkeypatch.setenv("FIRST_STEP_DB_PATH", str(tmp_path / "test.db"))
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["version"]


def test_health_degraded_when_db_unusable(tmp_path, monkeypatch):
    monkeypatch.setenv("FIRST_STEP_DB_PATH", str(tmp_path / "missing" / "dir" / "test.db"))
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "degraded"
    assert r.json()["database"] == "error"


def test_openapi_served():
    r = client.get("/api/openapi.json")
    assert r.status_code == 200
    assert "/api/health" in r.json()["paths"]
