
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from backend.app.security_audit import init_security_schema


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

            CREATE TABLE IF NOT EXISTS pending_payments (
                id TEXT PRIMARY KEY,
                sender_user_id INTEGER NOT NULL,
                recipient_wallet_id INTEGER NOT NULL,

                amount_paisa INTEGER NOT NULL
                    CHECK (amount_paisa > 0),

                remarks TEXT NOT NULL DEFAULT '',

                risk_score INTEGER NOT NULL
                    CHECK (risk_score BETWEEN 0 AND 100),

                risk_level TEXT NOT NULL
                    CHECK (risk_level IN ('medium', 'high')),

                findings_json TEXT NOT NULL,

                created_at_ms INTEGER NOT NULL,
                ready_at_ms INTEGER NOT NULL,
                expires_at_ms INTEGER NOT NULL,

                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (
                        status IN (
                            'pending',
                            'completed',
                            'cancelled',
                            'expired'
                        )
                    ),

                transaction_id INTEGER UNIQUE,

                CHECK (ready_at_ms >= created_at_ms),
                CHECK (expires_at_ms > ready_at_ms),

                CHECK (
                    (status = 'completed' AND transaction_id IS NOT NULL)
                    OR
                    (status != 'completed' AND transaction_id IS NULL)
                ),

                FOREIGN KEY (sender_user_id) REFERENCES users(id),
                FOREIGN KEY (recipient_wallet_id) REFERENCES wallets(id),
                FOREIGN KEY (transaction_id) REFERENCES transactions(id)
            );

            CREATE INDEX IF NOT EXISTS idx_transactions_sender
            ON transactions(sender_wallet_id);

            CREATE INDEX IF NOT EXISTS idx_transactions_recipient
            ON transactions(recipient_wallet_id);

            CREATE INDEX IF NOT EXISTS idx_pending_payments_sender
            ON pending_payments(sender_user_id, status);
        """)

        init_security_schema(connection)


if __name__ == "__main__":
    init_db()
    print(f"Database initialised: {DB_PATH}")
