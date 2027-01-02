
from datetime import datetime, timedelta, timezone

import pytest

from backend.app.database import get_db, init_db
from backend.app.metadata import (
    assess_wallet_payment,
    extract_transaction_metadata,
)
from backend.app.wallet import WalletError
from engine.risk import RiskLevel


NOW = datetime(
    2026, 12, 24, 12, 0, 0,
    tzinfo=timezone.utc,
)


def timestamp(value):
    return value.strftime("%Y-%m-%d %H:%M:%S")


@pytest.fixture
def metadata_db(tmp_path):
    db_path = tmp_path / "metadata_test.db"

    init_db(db_path)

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
                (
                    1,
                    "sender",
                    "test-hash",
                    timestamp(NOW - timedelta(days=365)),
                ),
                (
                    2,
                    "recipient",
                    "test-hash",
                    timestamp(NOW - timedelta(days=3)),
                ),
                (
                    3,
                    "merchant",
                    "test-hash",
                    timestamp(NOW - timedelta(days=365)),
                ),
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
                (10, 1, 10_000_000),
                (20, 2, 1_000_000),
                (30, 3, 1_000_000),
            ],
        )

    return db_path


def add_transaction(
    db_path,
    sender_wallet_id,
    recipient_wallet_id,
    amount_paisa,
    created_at,
):
    with get_db(db_path) as db:
        db.execute(
            """
            INSERT INTO transactions (
                sender_wallet_id,
                recipient_wallet_id,
                amount_paisa,
                remarks,
                created_at
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                sender_wallet_id,
                recipient_wallet_id,
                amount_paisa,
                "",
                timestamp(created_at),
            ),
        )


def read_metadata(
    db_path,
    recipient="recipient",
    amount=100_000,
    remarks="",
    sender_id=1,
):
    with get_db(db_path) as db:
        return extract_transaction_metadata(
            db=db,
            sender_user_id=sender_id,
            recipient_username=recipient,
            amount_paisa=amount,
            remarks=remarks,
            now=NOW,
        )


def test_recipient_account_age(metadata_db):
    metadata = read_metadata(metadata_db)

    assert metadata.recipient_age_days == 3


def test_first_time_recipient(metadata_db):
    metadata = read_metadata(metadata_db)

    assert metadata.first_time_recipient is True


def test_existing_recipient(metadata_db):
    add_transaction(
        metadata_db,
        10,
        20,
        50_000,
        NOW - timedelta(days=1),
    )

    metadata = read_metadata(metadata_db)

    assert metadata.first_time_recipient is False


def test_old_payment_still_identifies_known_recipient(metadata_db):
    add_transaction(
        metadata_db,
        10,
        20,
        50_000,
        NOW - timedelta(days=40),
    )

    metadata = read_metadata(metadata_db)

    assert metadata.first_time_recipient is False
    assert metadata.outgoing_count_30d == 0


def test_empty_transaction_history(metadata_db):
    metadata = read_metadata(metadata_db)

    assert metadata.outgoing_count_30d == 0
    assert metadata.outgoing_count_60m == 0
    assert metadata.outgoing_total_30d_minor == 0


def test_transaction_history_windows(metadata_db):
    transactions = [
        (100_000, NOW - timedelta(minutes=10)),
        (200_000, NOW - timedelta(minutes=60)),
        (300_000, NOW - timedelta(minutes=61)),
        (400_000, NOW - timedelta(days=30)),
        (500_000, NOW - timedelta(days=31)),
        (600_000, NOW + timedelta(minutes=1)),
    ]

    for amount, created_at in transactions:
        add_transaction(
            metadata_db,
            10,
            30,
            amount,
            created_at,
        )

    metadata = read_metadata(metadata_db)

    assert metadata.outgoing_count_60m == 2
    assert metadata.outgoing_count_30d == 4
    assert metadata.outgoing_total_30d_minor == 1_000_000


def test_incoming_transactions_excluded(metadata_db):
    add_transaction(
        metadata_db,
        30,
        10,
        250_000,
        NOW - timedelta(minutes=10),
    )

    metadata = read_metadata(metadata_db)

    assert metadata.outgoing_count_60m == 0
    assert metadata.outgoing_count_30d == 0


def test_unrelated_transactions_excluded(metadata_db):
    add_transaction(
        metadata_db,
        30,
        20,
        250_000,
        NOW - timedelta(minutes=10),
    )

    metadata = read_metadata(metadata_db)

    assert metadata.outgoing_count_30d == 0
    assert metadata.first_time_recipient is True


def test_username_normalisation(metadata_db):
    metadata = read_metadata(
        metadata_db,
        recipient="  RECIPIENT  ",
    )

    assert metadata.recipient_age_days == 3


def test_preserves_amount_and_remarks(metadata_db):
    metadata = read_metadata(
        metadata_db,
        amount=250_000,
        remarks="Processing fee",
    )

    assert metadata.amount_minor == 250_000
    assert metadata.remarks == "Processing fee"


def test_real_metadata_risk_assessment(metadata_db):
    result = assess_wallet_payment(
        sender_user_id=1,
        recipient_username="recipient",
        amount_paisa=100_000,
        remarks="Processing fee",
        db_path=metadata_db,
        now=NOW,
    )

    assert result.score == 75
    assert result.level == RiskLevel.HIGH
    assert result.delay_seconds == 15


def test_assessment_does_not_transfer_money(metadata_db):
    assess_wallet_payment(
        sender_user_id=1,
        recipient_username="recipient",
        amount_paisa=100_000,
        remarks="Processing fee",
        db_path=metadata_db,
        now=NOW,
    )

    with get_db(metadata_db) as db:
        sender_balance = db.execute(
            """
            SELECT balance_paisa
            FROM wallets
            WHERE user_id = 1
            """
        ).fetchone()["balance_paisa"]

        recipient_balance = db.execute(
            """
            SELECT balance_paisa
            FROM wallets
            WHERE user_id = 2
            """
        ).fetchone()["balance_paisa"]

        transaction_count = db.execute(
            "SELECT COUNT(*) AS total FROM transactions"
        ).fetchone()["total"]

    assert sender_balance == 10_000_000
    assert recipient_balance == 1_000_000
    assert transaction_count == 0


def test_unknown_recipient_rejected(metadata_db):
    with pytest.raises(
        WalletError,
        match="Recipient wallet not found",
    ):
        read_metadata(
            metadata_db,
            recipient="unknown",
        )


def test_unknown_sender_rejected(metadata_db):
    with pytest.raises(
        WalletError,
        match="Sender wallet not found",
    ):
        read_metadata(
            metadata_db,
            sender_id=999,
        )


def test_self_transfer_rejected(metadata_db):
    with pytest.raises(
        WalletError,
        match="Cannot transfer to your own wallet",
    ):
        read_metadata(
            metadata_db,
            recipient="sender",
        )


def test_insufficient_balance_rejected(metadata_db):
    with pytest.raises(
        WalletError,
        match="Insufficient balance",
    ):
        read_metadata(
            metadata_db,
            amount=20_000_000,
        )


@pytest.mark.parametrize(
    "amount",
    [0, -100, 10.5, True],
)
def test_invalid_amount_rejected(metadata_db, amount):
    with pytest.raises(
        WalletError,
        match="Invalid transaction amount",
    ):
        read_metadata(
            metadata_db,
            amount=amount,
        )


def test_remarks_length_rejected(metadata_db):
    with pytest.raises(
        WalletError,
        match="Invalid payment remarks",
    ):
        read_metadata(
            metadata_db,
            remarks="a" * 251,
        )


@pytest.mark.parametrize(
    "first_payment_age, expected_total",
    [
        (timedelta(hours=24), 3_000),
        # Familiar recipient: later payments are not added together.
        (timedelta(hours=24, seconds=1), 0),
    ],
)
def test_recent_total_to_new_recipient(
    metadata_db, first_payment_age, expected_total
):
    add_transaction(metadata_db, 10, 20, 2_000, NOW - first_payment_age)
    add_transaction(metadata_db, 10, 20, 1_000, NOW - timedelta(hours=1))
    add_transaction(metadata_db, 10, 30, 8_000, NOW - timedelta(hours=1))

    metadata = read_metadata(metadata_db)

    assert metadata.new_recipient_total_24h_minor == expected_total
