
import pytest

from backend.app.database import get_db
from backend.app.payments import (
    initiate_payment,
    confirm_payment,
    cancel_payment,
)
from backend.app.security_audit import get_security_overview
from backend.app.wallet import WalletError

from backend.tests.test_payments import (
    payment_db,
    NOW_MS,
    PAYMENT_AMOUNT,
    create_high_risk_payment,
)


def overview(db_path, user_id=1, now_ms=NOW_MS):
    with get_db(db_path) as db:
        db.execute("BEGIN")

        return get_security_overview(
            db,
            user_id,
            now_ms=now_ms,
        )


def test_empty_security_overview(payment_db):
    result = overview(payment_db)

    assert result["statistics"]["total_assessed"] == 0
    assert result["assessments"] == []


def test_low_risk_payment_logged(payment_db):
    initiate_payment(
        1,
        "merchant",
        PAYMENT_AMOUNT,
        "Lunch",
        payment_db,
        now_ms=NOW_MS,
    )

    result = overview(payment_db)

    assert result["statistics"]["total_assessed"] == 1
    assert result["statistics"]["low_risk"] == 1
    assert result["statistics"]["completed"] == 1

    record = result["assessments"][0]

    assert record["risk_level"] == "low"
    assert record["status"] == "completed"
    assert record["transaction_id"] is not None


def test_medium_risk_payment_logged(payment_db):
    initiate_payment(
        1,
        "recipient",
        PAYMENT_AMOUNT,
        "",
        payment_db,
        now_ms=NOW_MS,
    )

    stats = overview(payment_db)["statistics"]

    assert stats["total_assessed"] == 1
    assert stats["medium_risk"] == 1
    assert stats["pending"] == 1
    assert stats["mandatory_delays_required"] == 0


def test_high_risk_payment_logged(payment_db):
    create_high_risk_payment(payment_db)

    result = overview(payment_db)

    assert result["statistics"]["high_risk"] == 1
    assert result["statistics"]["mandatory_delays_required"] == 1
    assert result["statistics"]["pending"] == 1

    record = result["assessments"][0]

    assert record["risk_score"] == 80
    assert record["findings"]


def test_confirmation_updates_assessment_outcome(payment_db):
    payment = create_high_risk_payment(payment_db)

    confirm_payment(
        1,
        payment["payment_id"],
        payment_db,
        now_ms=NOW_MS + 15000,
    )

    result = overview(
        payment_db,
        now_ms=NOW_MS + 15000,
    )

    assert result["statistics"]["completed"] == 1
    assert result["statistics"]["pending"] == 0
    assert result["assessments"][0]["transaction_id"] is not None


def test_cancelled_payment_recorded(payment_db):
    payment = create_high_risk_payment(payment_db)

    cancel_payment(
        1,
        payment["payment_id"],
        payment_db,
        now_ms=NOW_MS + 5000,
    )

    result = overview(
        payment_db,
        now_ms=NOW_MS + 5000,
    )

    assert result["statistics"]["cancelled"] == 1
    assert result["statistics"]["completed"] == 0
    assert result["assessments"][0]["status"] == "cancelled"


def test_expired_pending_payment_reported(payment_db):
    create_high_risk_payment(payment_db)

    result = overview(
        payment_db,
        now_ms=NOW_MS + 300000,
    )

    assert result["statistics"]["expired"] == 1
    assert result["statistics"]["pending"] == 0


def test_security_record_isolation(payment_db):
    create_high_risk_payment(payment_db)

    other_user = overview(payment_db, user_id=3)

    assert other_user["statistics"]["total_assessed"] == 0
    assert other_user["assessments"] == []


def test_repeat_confirmation_not_counted_twice(payment_db):
    payment = create_high_risk_payment(payment_db)

    for _ in range(2):
        confirm_payment(
            1,
            payment["payment_id"],
            payment_db,
            now_ms=NOW_MS + 15000,
        )

    stats = overview(
        payment_db,
        now_ms=NOW_MS + 15000,
    )["statistics"]

    assert stats["total_assessed"] == 1
    assert stats["completed"] == 1


def test_invalid_payment_not_logged_as_assessed(payment_db):
    with pytest.raises(WalletError):
        initiate_payment(
            1,
            "unknown_recipient",
            PAYMENT_AMOUNT,
            "",
            payment_db,
            now_ms=NOW_MS,
        )

    result = overview(payment_db)

    assert result["statistics"]["total_assessed"] == 0
