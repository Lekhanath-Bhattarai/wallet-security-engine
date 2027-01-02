
import time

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
    recipient_id = register(client, "recipient_user")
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

        # Established recipient for low-risk regression tests.
        db.execute(
            """
            UPDATE users
            SET created_at = datetime('now', '-365 days')
            WHERE id = ?
            """,
            (recipient_id,),
        )

    return {
        "sender": login(client, "sender_user"),
        "recipient": login(client, "recipient_user"),
        "unrelated": login(client, "unrelated_user"),
    }


@pytest.fixture
def clock(monkeypatch):
    state = {
        "now": time.time_ns() // 1_000_000
    }

    monkeypatch.setattr(
        "backend.app.payments.current_time_ms",
        lambda: state["now"],
    )

    return state


def start_high_risk_payment(client, accounts):
    response = client.post(
        "/wallet/transfer",
        headers=accounts["sender"],
        json={
            "recipient_username": "unrelated_user",
            "amount_paisa": 100000,
            "remarks": "Processing fee",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "pending"
    assert data["risk_level"] == "high"
    assert data["delay_seconds"] == 15

    return data


def sender_balance(client, accounts):
    response = client.get(
        "/wallet/balance",
        headers=accounts["sender"],
    )

    assert response.status_code == 200
    return response.json()["balance_paisa"]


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
    assert response.json()["risk_level"] == "low"

    assert sender_balance(client, accounts) == 400000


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
    assert response.json()["status"] == "completed"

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

    response = client.post(
        "/auth/logout",
        headers=headers,
    )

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


@pytest.mark.parametrize(
    "action",
    ["confirm", "cancel"],
)
def test_payment_actions_require_authentication(client, action):
    response = client.post(
        f"/wallet/payments/test-payment/{action}"
    )

    assert response.status_code == 401


def test_high_risk_payment_lifecycle(
    client,
    accounts,
    clock,
):
    payment = start_high_risk_payment(client, accounts)

    assert sender_balance(client, accounts) == 500000

    payment_id = payment["payment_id"]

    history = client.get(
        "/wallet/history",
        headers=accounts["sender"],
    )

    assert history.json() == []

    clock["now"] += 14999

    early_response = client.post(
        f"/wallet/payments/{payment_id}/confirm",
        headers=accounts["sender"],
    )

    assert early_response.status_code == 400
    assert sender_balance(client, accounts) == 500000

    clock["now"] += 1

    completed = client.post(
        f"/wallet/payments/{payment_id}/confirm",
        headers=accounts["sender"],
    )

    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"

    assert sender_balance(client, accounts) == 400000

    repeated = client.post(
        f"/wallet/payments/{payment_id}/confirm",
        headers=accounts["sender"],
    )

    assert repeated.status_code == 200

    assert (
        repeated.json()["transaction_id"]
        == completed.json()["transaction_id"]
    )

    assert sender_balance(client, accounts) == 400000


def test_medium_risk_payment_confirmation(client, accounts):
    response = client.post(
        "/wallet/transfer",
        headers=accounts["sender"],
        json={
            "recipient_username": "unrelated_user",
            "amount_paisa": 100000,
            "remarks": "",
        },
    )

    assert response.status_code == 200

    payment = response.json()

    assert payment["status"] == "pending"
    assert payment["risk_level"] == "medium"
    assert payment["delay_seconds"] == 0

    assert sender_balance(client, accounts) == 500000

    confirmed = client.post(
        f"/wallet/payments/{payment['payment_id']}/confirm",
        headers=accounts["sender"],
    )

    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "completed"


@pytest.mark.parametrize(
    "action",
    ["confirm", "cancel"],
)
def test_other_user_cannot_manage_payment(
    client,
    accounts,
    action,
):
    payment = start_high_risk_payment(client, accounts)

    response = client.post(
        f"/wallet/payments/{payment['payment_id']}/{action}",
        headers=accounts["recipient"],
    )

    assert response.status_code == 400

    assert response.json()["detail"] == (
        "Pending payment not found"
    )

    assert sender_balance(client, accounts) == 500000


def test_cancelled_payment_cannot_complete(
    client,
    accounts,
):
    payment = start_high_risk_payment(client, accounts)

    payment_id = payment["payment_id"]

    cancelled = client.post(
        f"/wallet/payments/{payment_id}/cancel",
        headers=accounts["sender"],
    )

    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    confirmed = client.post(
        f"/wallet/payments/{payment_id}/confirm",
        headers=accounts["sender"],
    )

    assert confirmed.status_code == 400
    assert sender_balance(client, accounts) == 500000


def test_expired_payment_preserves_balance(
    client,
    accounts,
    clock,
):
    payment = start_high_risk_payment(client, accounts)

    clock["now"] += 300000

    response = client.post(
        f"/wallet/payments/{payment['payment_id']}/confirm",
        headers=accounts["sender"],
    )

    assert response.status_code == 200
    assert response.json()["status"] == "expired"

    assert sender_balance(client, accounts) == 500000


@pytest.mark.parametrize(
    "payload",
    [
        {"now_ms": 9999999999999},
        {"amount_paisa": 1},
        {"recipient_username": "recipient_user"},
    ],
)
def test_confirmation_rejects_client_supplied_fields(
    client,
    accounts,
    payload,
):
    payment = start_high_risk_payment(client, accounts)

    response = client.post(
        f"/wallet/payments/{payment['payment_id']}/confirm",
        headers=accounts["sender"],
        json=payload,
    )

    assert response.status_code == 422
    assert sender_balance(client, accounts) == 500000


def test_transfer_rejects_client_supplied_risk_score(
    client,
    accounts,
):
    response = client.post(
        "/wallet/transfer",
        headers=accounts["sender"],
        json={
            "recipient_username": "unrelated_user",
            "amount_paisa": 100000,
            "remarks": "Processing fee",
            "risk_score": 0,
        },
    )

    assert response.status_code == 422
    assert sender_balance(client, accounts) == 500000


def test_repeated_wrong_passwords_are_blocked(client):
    register(client, "guess_target")
    wrong = {"username": "guess_target", "password": "WrongPassword123"}

    codes = [
        client.post("/auth/login", json=wrong).status_code
        for _ in range(5)
    ]
    response = client.post(
        "/auth/login",
        json={"username": "guess_target", "password": PASSWORD},
    )

    assert codes == [401] * 5
    assert response.status_code == 429
    assert 0 < int(response.headers["Retry-After"]) <= 300
