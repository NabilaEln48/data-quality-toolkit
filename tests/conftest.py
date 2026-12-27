import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture()
def client(tmp_path):
    app = create_app(str(tmp_path / "test.db"))
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def rows():
    return [
        {"id": 1, "email": "a@example.com", "status": "paid", "amount": 10.0,
         "ordered_at": "2026-12-26T10:00:00"},
        {"id": 2, "email": "b@example.com", "status": "shipped", "amount": 20.0,
         "ordered_at": "2026-12-26T11:00:00"},
        {"id": 3, "email": None, "status": "paid", "amount": 30.0,
         "ordered_at": "2026-12-26T12:00:00"},
        {"id": 4, "email": "d@example.com", "status": "paid", "amount": 40.0,
         "ordered_at": "2026-12-26T13:00:00"},
    ]
