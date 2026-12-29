from auth import app
from fastapi.testclient import TestClient

client = TestClient(app, raise_server_exceptions=False)


def test_invalid():
    response = client.post("/login", json={"name": "ada", "code": "wrong"})
    assert response.status_code == 401 and response.json() == {"detail": "invalid"}


def test_missing():
    assert client.post("/login", json={"name": "ada"}).status_code == 422


def test_health():
    response = client.get("/health")
    assert response.status_code == 200 and response.json() == {"ready": True}
