import pytest

from parking import db


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    """Every test gets its own empty, seeded database."""
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "parking.db"))
    db.Database().init_db()
    yield
