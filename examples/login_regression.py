from auth import app
from fastapi.testclient import TestClient


def test_valid_login():
    client = TestClient(app, raise_server_exceptions=False)
    for name, key in (("ada", 17), ("sam", 23)):
        response = client.post("/login", json={"name": name, "code": "demo"})
        assert response.status_code == 200, "valid login"
        assert response.json() == {"id": key, "name": name}, "shape"
