
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest

from backend.app.database import get_db, init_db
from backend.app.payments import (
    initiate_payment,
    confirm_payment,
    cancel_payment,
)
from backend.app.wallet import WalletError, get_balance


NOW = datetime(
    2026, 12, 24, 12, 0, 0,
    tzinfo=timezone.utc,
)

NOW_MS = int(NOW.timestamp() * 1000)

INITIAL_BALANCE = 10_000_000
RECIPIENT_BALANCE = 1_000_000
PAYMENT_AMOUNT = 100_000


@pytest.fixture
def payment_db(tmp_path):
    db_path = tmp_path / "payments_test.db"

    init_db(db_path)

    def created_at(days):
        return (
            NOW - timedelta(days=days)
        ).strftime("%Y-%m-%d %H:%M:%S")

    with get_db(db_path) as db:
        db.executemany(
            """
            INSERT INTO users (
                id,
                username,
                password_hash,
                created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            [
                (1, "sender", "test-hash", created_at(365)),
                (2, "recipient", "test-hash", created_at(3)),
                (3, "merchant", "test-hash", created_at(365)),
            ],
        )

        db.executemany(
            """
            INSERT INTO wallets (
                id,
                user_id,
                balance_paisa
            )
            VALUES (?, ?, ?)
            """,
            [
                (10, 1, INITIAL_BALANCE),
                (20, 2, RECIPIENT_BALANCE),
                (30, 3, RECIPIENT_BALANCE),
            ],
        )

    return db_path


def create_high_risk_payment(db_path):
    return initiate_payment(
        sender_user_id=1,
        recipient_username="recipient",
        amount_paisa=PAYMENT_AMOUNT,
        remarks="Processing fee",
        db_path=db_path,
        now_ms=NOW_MS,
    )


def transaction_count(db_path):
    with get_db(db_path) as db:
        return db.execute(
            "SELECT COUNT(*) FROM transactions"
        ).fetchone()[0]


def assert_balances_unchanged(db_path):
    assert (
        get_balance(1, db_path)["balance_paisa"]
        == INITIAL_BALANCE
    )

    assert (
        get_balance(2, db_path)["balance_paisa"]
        == RECIPIENT_BALANCE
    )

    assert transaction_count(db_path) == 0


def test_low_risk_payment_completes_immediately(payment_db):
    result = initiate_payment(
        sender_user_id=1,
        recipient_username="merchant",
        amount_paisa=PAYMENT_AMOUNT,
        remarks="Lunch",
        db_path=payment_db,
        now_ms=NOW_MS,
    )

    assert result["status"] == "completed"
    assert result["risk_level"] == "low"
    assert result["delay_seconds"] == 0

    assert transaction_count(payment_db) == 1

    assert (
        get_balance(1, payment_db)["balance_paisa"]
        == INITIAL_BALANCE - PAYMENT_AMOUNT
    )


def test_medium_risk_requires_confirmation(payment_db):
    result = initiate_payment(
        sender_user_id=1,
        recipient_username="recipient",
        amount_paisa=PAYMENT_AMOUNT,
        remarks="",
        db_path=payment_db,
        now_ms=NOW_MS,
    )

    assert result["risk_level"] == "medium"
    assert result["status"] == "pending"
    assert result["delay_seconds"] == 0

    assert_balances_unchanged(payment_db)

    confirmed = confirm_payment(
        1,
        result["payment_id"],
        payment_db,
        now_ms=NOW_MS,
    )

    assert confirmed["status"] == "completed"


def test_high_risk_payment_is_pending(payment_db):
    result = create_high_risk_payment(payment_db)

    assert result["status"] == "pending"
    assert result["risk_level"] == "high"
    assert result["risk_score"] == 80
    assert result["delay_seconds"] == 15
    assert result["ready_at_ms"] == NOW_MS + 15_000

    assert_balances_unchanged(payment_db)


@pytest.mark.parametrize(
    "elapsed_ms",
    [0, 1000, 5000, 10000, 14999],
)
def test_premature_confirmation_rejected(
    payment_db,
    elapsed_ms,
):
    payment = create_high_risk_payment(payment_db)

    with pytest.raises(
        WalletError,
        match="Mandatory warning delay is still active",
    ):
        confirm_payment(
            1,
            payment["payment_id"],
            payment_db,
            now_ms=NOW_MS + elapsed_ms,
        )

    assert_balances_unchanged(payment_db)


def test_confirmation_at_exact_delay_boundary(payment_db):
    payment = create_high_risk_payment(payment_db)

    result = confirm_payment(
        1,
        payment["payment_id"],
        payment_db,
        now_ms=NOW_MS + 15_000,
    )

    assert result["status"] == "completed"
    assert transaction_count(payment_db) == 1

    assert (
        get_balance(1, payment_db)["balance_paisa"]
        == INITIAL_BALANCE - PAYMENT_AMOUNT
    )

    assert (
        get_balance(2, payment_db)["balance_paisa"]
        == RECIPIENT_BALANCE + PAYMENT_AMOUNT
    )


def test_duplicate_confirmation_does_not_transfer_twice(
    payment_db,
):
    payment = create_high_risk_payment(payment_db)

    first = confirm_payment(
        1,
        payment["payment_id"],
        payment_db,
        now_ms=NOW_MS + 15_000,
    )

    second = confirm_payment(
        1,
        payment["payment_id"],
        payment_db,
        now_ms=NOW_MS + 16_000,
    )

    assert first["transaction_id"] == second["transaction_id"]
    assert transaction_count(payment_db) == 1

    assert (
        get_balance(1, payment_db)["balance_paisa"]
        == INITIAL_BALANCE - PAYMENT_AMOUNT
    )


def test_concurrent_confirmation_transfers_only_once(
    payment_db,
):
    payment = create_high_risk_payment(payment_db)

    def confirm():
        return confirm_payment(
            1,
            payment["payment_id"],
            payment_db,
            now_ms=NOW_MS + 15_000,
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(confirm)
        second = executor.submit(confirm)

        first_result = first.result()
        second_result = second.result()

    assert (
        first_result["transaction_id"]
        == second_result["transaction_id"]
    )

    assert transaction_count(payment_db) == 1


def test_other_user_cannot_confirm_payment(payment_db):
    payment = create_high_risk_payment(payment_db)

    with pytest.raises(
        WalletError,
        match="Pending payment not found",
    ):
        confirm_payment(
            3,
            payment["payment_id"],
            payment_db,
            now_ms=NOW_MS + 15_000,
        )

    assert_balances_unchanged(payment_db)


def test_other_user_cannot_cancel_payment(payment_db):
    payment = create_high_risk_payment(payment_db)

    with pytest.raises(
        WalletError,
        match="Pending payment not found",
    ):
        cancel_payment(
            3,
            payment["payment_id"],
            payment_db,
            now_ms=NOW_MS,
        )

    assert_balances_unchanged(payment_db)


def test_cancelled_payment_preserves_balances(payment_db):
    payment = create_high_risk_payment(payment_db)

    result = cancel_payment(
        1,
        payment["payment_id"],
        payment_db,
        now_ms=NOW_MS + 5000,
    )

    assert result["status"] == "cancelled"
    assert_balances_unchanged(payment_db)


def test_cancelled_payment_cannot_be_confirmed(payment_db):
    payment = create_high_risk_payment(payment_db)

    cancel_payment(
        1,
        payment["payment_id"],
        payment_db,
        now_ms=NOW_MS + 5000,
    )

    with pytest.raises(
        WalletError,
        match="Payment has been cancelled",
    ):
        confirm_payment(
            1,
            payment["payment_id"],
            payment_db,
            now_ms=NOW_MS + 15_000,
        )

    assert_balances_unchanged(payment_db)


def test_expired_payment_cannot_transfer_funds(payment_db):
    payment = create_high_risk_payment(payment_db)

    result = confirm_payment(
        1,
        payment["payment_id"],
        payment_db,
        now_ms=NOW_MS + 300_000,
    )

    assert result["status"] == "expired"
    assert_balances_unchanged(payment_db)


def test_insufficient_balance_rechecked_on_confirmation(
    payment_db,
):
    payment = create_high_risk_payment(payment_db)

    with get_db(payment_db) as db:
        db.execute(
            """
            UPDATE wallets
            SET balance_paisa = 0
            WHERE user_id = 1
            """
        )

    with pytest.raises(
        WalletError,
        match="Insufficient balance",
    ):
        confirm_payment(
            1,
            payment["payment_id"],
            payment_db,
            now_ms=NOW_MS + 15_000,
        )

    assert transaction_count(payment_db) == 0

    assert (
        get_balance(2, payment_db)["balance_paisa"]
        == RECIPIENT_BALANCE
    )


def test_completed_payment_cannot_be_cancelled(payment_db):
    payment = create_high_risk_payment(payment_db)

    confirm_payment(
        1,
        payment["payment_id"],
        payment_db,
        now_ms=NOW_MS + 15_000,
    )

    with pytest.raises(
        WalletError,
        match="Completed payment cannot be cancelled",
    ):
        cancel_payment(
            1,
            payment["payment_id"],
            payment_db,
            now_ms=NOW_MS + 16_000,
        )

    assert transaction_count(payment_db) == 1


def test_unknown_payment_rejected(payment_db):
    with pytest.raises(
        WalletError,
        match="Pending payment not found",
    ):
        confirm_payment(
            1,
            "nonexistent-payment",
            payment_db,
            now_ms=NOW_MS,
        )


def test_warning_timer_starts_after_assessment(
    payment_db,
    monkeypatch,
):
    times = iter([NOW_MS, NOW_MS + 100])

    monkeypatch.setattr(
        "backend.app.payments.current_time_ms",
        lambda: next(times),
    )

    result = initiate_payment(
        sender_user_id=1,
        recipient_username="recipient",
        amount_paisa=PAYMENT_AMOUNT,
        remarks="Processing fee",
        db_path=payment_db,
    )

    assert result["ready_at_ms"] == NOW_MS + 100 + 15_000
