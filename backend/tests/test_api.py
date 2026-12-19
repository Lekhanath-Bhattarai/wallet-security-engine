
import pytest
from fastapi.testclient import TestClient

from backend.app.database import get_db, init_db
from backend.app.main import create_app


PASSWORD = "DemoPassword123!"


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "api_test.db"
    init_db(path)
    return path


@pytest.fixture
def client(db_path):
    app = create_app(db_path)

    with TestClient(app) as test_client:
        yield test_client


def register(client, username):
    response = client.post(
        "/auth/register",
        json={
            "username": username,
            "password": PASSWORD,
        },
    )

    assert response.status_code == 201
    return response.json()["user_id"]


def login(client, username):
    response = client.post(
        "/auth/login",
        json={
            "username": username,
            "password": PASSWORD,
        },
    )

    assert response.status_code == 200

    return {
        "Authorization": (
            f"Bearer {response.json()['access_token']}"
        )
    }


@pytest.fixture
def accounts(client, db_path):
    sender_id = register(client, "sender_user")
    register(client, "recipient_user")
    register(client, "unrelated_user")

    with get_db(db_path) as db:
        db.execute(
            """
            UPDATE wallets
            SET balance_paisa = ?
            WHERE user_id = ?
            """,
            (500000, sender_id),
        )

    return {
        "sender": login(client, "sender_user"),
        "recipient": login(client, "recipient_user"),
        "unrelated": login(client, "unrelated_user"),
    }


def test_registration_and_profile(client):
    register(client, "demo_user")
    headers = login(client, "demo_user")

    response = client.get("/auth/me", headers=headers)

    assert response.status_code == 200
    assert response.json()["username"] == "demo_user"


@pytest.mark.parametrize(
    "endpoint",
    [
        "/auth/me",
        "/wallet/balance",
        "/wallet/history",
    ],
)
def test_protected_endpoints(client, endpoint):
    response = client.get(endpoint)

    assert response.status_code == 401


def test_transfer_requires_authentication(client):
    response = client.post(
        "/wallet/transfer",
        json={
            "recipient_username": "recipient_user",
            "amount_paisa": 10000,
        },
    )

    assert response.status_code == 401


def test_successful_api_transfer(client, accounts):
    response = client.post(
        "/wallet/transfer",
        headers=accounts["sender"],
        json={
            "recipient_username": "recipient_user",
            "amount_paisa": 100000,
            "remarks": "Test payment",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "completed"

    balance = client.get(
        "/wallet/balance",
        headers=accounts["sender"],
    )

    assert balance.json()["balance_paisa"] == 400000


def test_history_isolation(client, accounts):
    response = client.post(
        "/wallet/transfer",
        headers=accounts["sender"],
        json={
            "recipient_username": "recipient_user",
            "amount_paisa": 10000,
        },
    )

    assert response.status_code == 200

    history = client.get(
        "/wallet/history",
        headers=accounts["unrelated"],
    )

    assert history.status_code == 200
    assert history.json() == []


def test_invalid_credentials(client):
    register(client, "demo_user")

    response = client.post(
        "/auth/login",
        json={
            "username": "demo_user",
            "password": "IncorrectPassword",
        },
    )

    assert response.status_code == 401


def test_logout_invalidates_session(client):
    register(client, "demo_user")
    headers = login(client, "demo_user")

    response = client.post("/auth/logout", headers=headers)

    assert response.status_code == 200

    response = client.get("/auth/me", headers=headers)

    assert response.status_code == 401


def test_invalid_transfer_amount(client, accounts):
    response = client.post(
        "/wallet/transfer",
        headers=accounts["sender"],
        json={
            "recipient_username": "recipient_user",
            "amount_paisa": -100,
        },
    )

    assert response.status_code == 422
