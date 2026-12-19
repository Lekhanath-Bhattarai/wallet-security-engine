
import pytest

from backend.app.database import get_db, init_db
from backend.app.wallet import (
    WalletError,
    get_balance,
    get_transaction_history,
    transfer_money,
)


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "wallet_test.db"
    init_db(path)

    with get_db(path) as db:
        db.executemany(
            """
            INSERT INTO users (id, username, password_hash)
            VALUES (?, ?, ?)
            """,
            [
                (1, "user_a", "test_placeholder"),
                (2, "user_b", "test_placeholder"),
                (3, "user_c", "test_placeholder"),
            ],
        )

        db.executemany(
            """
            INSERT INTO wallets (user_id, balance_paisa)
            VALUES (?, ?)
            """,
            [
                (1, 500000),
                (2, 100000),
                (3, 50000),
            ],
        )

    return path


def test_get_balance(db_path):
    balance = get_balance(1, db_path)

    assert balance["balance_paisa"] == 500000


def test_successful_transfer(db_path):
    result = transfer_money(
        1, "user_b", 150000, "Test payment", db_path
    )

    assert result["status"] == "completed"
    assert get_balance(1, db_path)["balance_paisa"] == 350000
    assert get_balance(2, db_path)["balance_paisa"] == 250000


def test_balance_conservation(db_path):
    before = sum(
        get_balance(i, db_path)["balance_paisa"]
        for i in (1, 2)
    )

    transfer_money(1, "user_b", 100000, "", db_path)

    after = sum(
        get_balance(i, db_path)["balance_paisa"]
        for i in (1, 2)
    )

    assert before == after


def test_insufficient_balance(db_path):
    with pytest.raises(WalletError):
        transfer_money(1, "user_b", 600000, "", db_path)

    assert get_balance(1, db_path)["balance_paisa"] == 500000
    assert get_balance(2, db_path)["balance_paisa"] == 100000
    assert get_transaction_history(1, db_path) == []


@pytest.mark.parametrize("amount", [0, -100, 10.5, True])
def test_invalid_amount(db_path, amount):
    with pytest.raises(WalletError):
        transfer_money(1, "user_b", amount, "", db_path)


def test_self_transfer(db_path):
    with pytest.raises(WalletError):
        transfer_money(1, "user_a", 1000, "", db_path)


def test_unknown_recipient(db_path):
    with pytest.raises(WalletError):
        transfer_money(1, "unknown_user", 1000, "", db_path)


def test_transaction_history(db_path):
    transfer_money(1, "user_b", 10000, "Test", db_path)

    sender_history = get_transaction_history(1, db_path)
    recipient_history = get_transaction_history(2, db_path)

    assert len(sender_history) == 1
    assert len(recipient_history) == 1
    assert sender_history[0]["direction"] == "sent"
    assert recipient_history[0]["direction"] == "received"
    assert sender_history[0]["amount_paisa"] == 10000


def test_unrelated_user_history(db_path):
    transfer_money(1, "user_b", 10000, "", db_path)

    assert get_transaction_history(3, db_path) == []
