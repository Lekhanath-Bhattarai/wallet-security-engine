
import pytest

from backend.app.database import get_db

from backend.tests.test_api import (
    client,
    accounts,
    db_path,
    start_high_risk_payment,
)


@pytest.mark.parametrize(
    "endpoint",
    [
        "/wallet/security",
        "/wallet/payments/pending",
    ],
)
def test_security_endpoints_require_authentication(
    client,
    endpoint,
):
    response = client.get(endpoint)

    assert response.status_code == 401


def test_empty_security_dashboard(client, accounts):
    response = client.get(
        "/wallet/security",
        headers=accounts["sender"],
    )

    assert response.status_code == 200

    data = response.json()

    assert data["statistics"]["total_assessed"] == 0
    assert data["assessments"] == []


def test_dashboard_reports_assessed_payments(
    client,
    accounts,
):
    low_risk = client.post(
        "/wallet/transfer",
        headers=accounts["sender"],
        json={
            "recipient_username": "recipient_user",
            "amount_paisa": 10000,
            "remarks": "Lunch",
        },
    )

    assert low_risk.status_code == 200
    assert low_risk.json()["status"] == "completed"

    payment = start_high_risk_payment(client, accounts)

    response = client.get(
        "/wallet/security",
        headers=accounts["sender"],
    )

    assert response.status_code == 200

    data = response.json()
    statistics = data["statistics"]

    assert statistics["total_assessed"] == 2
    assert statistics["low_risk"] == 1
    assert statistics["high_risk"] == 1
    assert statistics["completed"] == 1
    assert statistics["pending"] == 1

    assert statistics["mandatory_delays_required"] == 1

    cancellation = client.post(
        f"/wallet/payments/{payment['payment_id']}/cancel",
        headers=accounts["sender"],
    )

    assert cancellation.status_code == 200

    updated = client.get(
        "/wallet/security",
        headers=accounts["sender"],
    ).json()

    assert updated["statistics"]["total_assessed"] == 2
    assert updated["statistics"]["pending"] == 0
    assert updated["statistics"]["cancelled"] == 1


def test_security_dashboard_user_isolation(
    client,
    accounts,
):
    start_high_risk_payment(client, accounts)

    response = client.get(
        "/wallet/security?user_id=1",
        headers=accounts["recipient"],
    )

    assert response.status_code == 200
    assert response.json()["statistics"]["total_assessed"] == 0
    assert response.json()["assessments"] == []


def test_pending_payment_recovery(client, accounts):
    payment = start_high_risk_payment(client, accounts)

    response = client.get(
        "/wallet/payments/pending",
        headers=accounts["sender"],
    )

    assert response.status_code == 200

    pending = response.json()

    assert len(pending) == 1

    recovered = pending[0]

    assert recovered["payment_id"] == payment["payment_id"]
    assert recovered["risk_level"] == "high"
    assert recovered["delay_seconds"] == 15
    assert 0 <= recovered["remaining_ms"] <= 15000
    assert 270000 < recovered["expires_in_ms"] <= 300000
    assert recovered["amount_paisa"] == 100000


def test_pending_payment_user_isolation(
    client,
    accounts,
):
    start_high_risk_payment(client, accounts)

    response = client.get(
        "/wallet/payments/pending",
        headers=accounts["recipient"],
    )

    assert response.status_code == 200
    assert response.json() == []


def test_cancelled_payment_not_recoverable(
    client,
    accounts,
):
    payment = start_high_risk_payment(client, accounts)

    response = client.post(
        f"/wallet/payments/{payment['payment_id']}/cancel",
        headers=accounts["sender"],
    )

    assert response.status_code == 200

    pending = client.get(
        "/wallet/payments/pending",
        headers=accounts["sender"],
    )

    assert pending.json() == []


def test_expired_payment_not_recoverable(
    client,
    accounts,
    db_path,
):
    payment = start_high_risk_payment(client, accounts)

    # Simulate an expired payment without waiting five minutes.
    with get_db(db_path) as db:
        db.execute(
            """
            UPDATE pending_payments
            SET created_at_ms = created_at_ms - 600000,
                ready_at_ms = ready_at_ms - 600000,
                expires_at_ms = expires_at_ms - 600000
            WHERE id = ?
            """,
            (payment["payment_id"],),
        )

    response = client.get(
        "/wallet/payments/pending",
        headers=accounts["sender"],
    )

    assert response.status_code == 200
    assert response.json() == []
