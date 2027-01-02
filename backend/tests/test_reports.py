import pytest

from backend.app.database import get_db
from backend.app.metadata import assess_wallet_payment
from backend.app.reports import DAY_MS, REPORT_VALID_DAYS, count_reports
from backend.tests.test_api import (  # noqa: F401
    client,
    db_path,
    login,
    register,
)
from engine.risk import RiskLevel


@pytest.fixture
def people(client, db_path):
    """Three payers and a year-old account that nobody has paid."""
    names = ["victim_one", "victim_two", "next_person", "old_account"]
    ids = {name: register(client, name) for name in names}

    with get_db(db_path) as db:
        db.execute("UPDATE wallets SET balance_paisa = 1000000")
        db.execute(
            "UPDATE users SET created_at = datetime('now', '-400 days')"
        )

    return ids, {name: login(client, name) for name in names}


def pay_and_report(client, headers):
    client.post(
        "/wallet/transfer",
        headers=headers,
        json={
            "recipient_username": "old_account",
            "amount_paisa": 10000,
            "remarks": "phone",
        },
    )
    record = client.get("/wallet/security", headers=headers).json()
    assessment = record["assessments"][0]
    assert assessment["reported"] is False

    return client.post(
        f"/wallet/security/{assessment['id']}/report", headers=headers
    )


def risk_for(name, ids, db_path):
    return assess_wallet_payment(
        ids[name], "old_account", 10000, "phone", db_path
    )


def test_reports_warn_then_delay_the_next_person(client, people, db_path):
    ids, headers = people
    assert risk_for("next_person", ids, db_path).score == 15

    assert pay_and_report(client, headers["victim_one"]).status_code == 200
    after_one = risk_for("next_person", ids, db_path)
    assert (after_one.score, after_one.level) == (40, RiskLevel.MEDIUM)

    assert pay_and_report(client, headers["victim_two"]).status_code == 200
    after_two = risk_for("next_person", ids, db_path)
    assert (after_two.score, after_two.level) == (60, RiskLevel.HIGH)
    assert after_two.delay_seconds == 15


def test_same_person_counts_once(client, people, db_path):
    ids, headers = people
    pay_and_report(client, headers["victim_one"])

    record = client.get(
        "/wallet/security", headers=headers["victim_one"]
    ).json()["assessments"][0]
    assert record["reported"] is True

    for _ in range(3):
        client.post(
            f"/wallet/security/{record['id']}/report",
            headers=headers["victim_one"],
        )

    assert risk_for("next_person", ids, db_path).score == 40


def test_cannot_report_using_another_users_payment(client, people, db_path):
    ids, headers = people
    pay_and_report(client, headers["victim_one"])

    response = client.post(
        "/wallet/security/1/report", headers=headers["next_person"]
    )

    assert response.status_code == 404
    assert risk_for("next_person", ids, db_path).score == 40


def test_report_requires_login(client):
    assert client.post("/wallet/security/1/report").status_code == 401


def test_old_reports_stop_counting(client, people, db_path):
    ids, headers = people
    pay_and_report(client, headers["victim_one"])

    with get_db(db_path) as db:
        wallet, created = db.execute(
            "SELECT recipient_wallet_id, created_at_ms FROM recipient_reports"
        ).fetchone()
        limit = created + REPORT_VALID_DAYS * DAY_MS

        assert count_reports(db, wallet, limit - 1) == 1
        assert count_reports(db, wallet, limit) == 0
