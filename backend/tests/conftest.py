import pytest


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    # Never touch data/first_step.db from tests.
    monkeypatch.setenv("FIRST_STEP_DB_PATH", str(tmp_path / "default-test.db"))


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from first_step.main import app

    with TestClient(app) as c:  # runs startup migrations
        yield c
