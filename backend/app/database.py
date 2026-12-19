
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[1] / "wallet.db"


@contextmanager
def get_db(db_path=DB_PATH):
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    try:
        with connection:
            yield connection
    finally:
        connection.close()


def init_db(db_path=DB_PATH):
    with get_db(db_path) as connection:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS wallets (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL UNIQUE,
                balance_paisa INTEGER NOT NULL DEFAULT 0
                    CHECK (balance_paisa >= 0),
                FOREIGN KEY (user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY,
                sender_wallet_id INTEGER NOT NULL,
                recipient_wallet_id INTEGER NOT NULL,
                amount_paisa INTEGER NOT NULL
                    CHECK (amount_paisa > 0),
                remarks TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

                CHECK (sender_wallet_id != recipient_wallet_id),

                FOREIGN KEY (sender_wallet_id) REFERENCES wallets(id),
                FOREIGN KEY (recipient_wallet_id) REFERENCES wallets(id)
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                expires_at INTEGER NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
                    ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_transactions_sender
            ON transactions(sender_wallet_id);

            CREATE INDEX IF NOT EXISTS idx_transactions_recipient
            ON transactions(recipient_wallet_id);
        """)


if __name__ == "__main__":
    init_db()
    print(f"Database initialised: {DB_PATH}")
