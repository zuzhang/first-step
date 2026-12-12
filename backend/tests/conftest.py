import pytest


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    # Never touch data/first_step.db from tests.
    monkeypatch.setenv("FIRST_STEP_DB_PATH", str(tmp_path / "default-test.db"))
