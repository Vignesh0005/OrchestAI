from fastapi.testclient import TestClient

from app.database import Base, engine
from app.main import app


client = TestClient(app)


def setup_module() -> None:
    Base.metadata.create_all(bind=engine)


def teardown_module() -> None:
    Base.metadata.drop_all(bind=engine)


def test_signup_session_and_logout() -> None:
    signup = client.post(
        "/api/auth/signup",
        json={
            "full_name": "Test User",
            "email": "test@example.com",
            "password": "safe-password-123",
        },
    )
    assert signup.status_code == 201
    assert signup.json()["user"]["email"] == "test@example.com"
    assert "orchestai_session" in signup.cookies

    current = client.get("/api/auth/me")
    assert current.status_code == 200
    assert current.json()["full_name"] == "Test User"

    logout = client.post("/api/auth/logout")
    assert logout.status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_signin_and_duplicate_email() -> None:
    duplicate = client.post(
        "/api/auth/signup",
        json={
            "full_name": "Another User",
            "email": "TEST@example.com",
            "password": "safe-password-456",
        },
    )
    assert duplicate.status_code == 409

    wrong_password = client.post(
        "/api/auth/signin",
        json={"email": "test@example.com", "password": "wrong-password"},
    )
    assert wrong_password.status_code == 401

    signin = client.post(
        "/api/auth/signin",
        json={"email": "test@example.com", "password": "safe-password-123"},
    )
    assert signin.status_code == 200
    assert signin.json()["user"]["full_name"] == "Test User"
