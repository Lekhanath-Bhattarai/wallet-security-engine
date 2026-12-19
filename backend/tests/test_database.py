
import sqlite3

import pytest

from backend.app.database import get_db, init_db


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "test_wallet.db"
    init_db(path)
    return path


@pytest.fixture
def wallets(db_path):
    with get_db(db_path) as db:
        db.executemany(
            "INSERT INTO users (id, username, password_hash) VALUES (?, ?, ?)",
            [
                (1, "test_user_a", "test_placeholder"),
                (2, "test_user_b", "test_placeholder"),
            ],
        )

        db.executemany(
            "INSERT INTO wallets (id, user_id, balance_paisa) VALUES (?, ?, ?)",
            [(1, 1, 500000), (2, 2, 100000)],
        )


def test_database_initialisation(db_path):
    with get_db(db_path) as db:
        tables = {
            row["name"]
            for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type = ?",
                ("table",),
            )
        }

    assert {"users", "wallets", "transactions"}.issubset(tables)


def test_initialisation_is_repeatable(db_path):
    init_db(db_path)
    init_db(db_path)


def test_duplicate_username_rejected(db_path, wallets):
    with pytest.raises(sqlite3.IntegrityError):
        with get_db(db_path) as db:
            db.execute(
                "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                ("test_user_a", "test_placeholder"),
            )


def test_invalid_user_reference_rejected(db_path):
    with pytest.raises(sqlite3.IntegrityError):
        with get_db(db_path) as db:
            db.execute(
                "INSERT INTO wallets (user_id, balance_paisa) VALUES (?, ?)",
                (999, 10000),
            )


def test_negative_balance_rejected(db_path, wallets):
    with pytest.raises(sqlite3.IntegrityError):
        with get_db(db_path) as db:
            db.execute(
                "UPDATE wallets SET balance_paisa = ? WHERE id = ?",
                (-100, 1),
            )


@pytest.mark.parametrize("amount", [0, -100])
def test_invalid_transaction_amount_rejected(db_path, wallets, amount):
    with pytest.raises(sqlite3.IntegrityError):
        with get_db(db_path) as db:
            db.execute(
                """
                INSERT INTO transactions
                (sender_wallet_id, recipient_wallet_id, amount_paisa)
                VALUES (?, ?, ?)
                """,
                (1, 2, amount),
            )


def test_self_transfer_rejected(db_path, wallets):
    with pytest.raises(sqlite3.IntegrityError):
        with get_db(db_path) as db:
            db.execute(
                """
                INSERT INTO transactions
                (sender_wallet_id, recipient_wallet_id, amount_paisa)
                VALUES (?, ?, ?)
                """,
                (1, 1, 10000),
            )
