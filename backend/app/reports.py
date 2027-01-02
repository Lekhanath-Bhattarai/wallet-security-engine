"""Scam reports: one victim's report warns the next person.

Some scams cannot be recognised from the payment itself, for example a
first payment with the remark "phone". A report adds information that the
payment alone does not contain.
"""

import time

from backend.app.wallet import WalletError

# Old reports stop counting, so a mistaken report does not last forever.
REPORT_VALID_DAYS = 90
DAY_MS = 24 * 60 * 60 * 1000


def init_report_schema(db):
    """Create the reports table. One person can report an account once."""
    db.executescript("""
        CREATE TABLE IF NOT EXISTS recipient_reports (
            reporter_user_id INTEGER NOT NULL,
            recipient_wallet_id INTEGER NOT NULL,
            created_at_ms INTEGER NOT NULL,
            PRIMARY KEY (recipient_wallet_id, reporter_user_id),
            FOREIGN KEY (reporter_user_id) REFERENCES users(id),
            FOREIGN KEY (recipient_wallet_id) REFERENCES wallets(id)
        );
    """)


def report_recipient(db, user_id, assessment_id, *, now_ms=None):
    """Report the recipient of one of the user's own payments.

    Starting from a recorded payment means that an account cannot be
    reported by someone who never tried to pay it.
    """
    now_ms = time.time_ns() // 1_000_000 if now_ms is None else now_ms

    assessment = db.execute(
        """
        SELECT recipient_wallet_id
        FROM security_assessments
        WHERE id = ? AND sender_user_id = ?
        """,
        (assessment_id, user_id),
    ).fetchone()

    if assessment is None:
        raise WalletError("Payment record not found")

    # Reporting again only renews the date. It never counts twice.
    db.execute(
        """
        INSERT INTO recipient_reports (
            reporter_user_id, recipient_wallet_id, created_at_ms
        )
        VALUES (?, ?, ?)
        ON CONFLICT (recipient_wallet_id, reporter_user_id) DO UPDATE
        SET created_at_ms = excluded.created_at_ms
        """,
        (user_id, assessment["recipient_wallet_id"], now_ms),
    )

    return {"status": "reported"}


def count_reports(db, recipient_wallet_id, now_ms):
    """Count the different people who reported this account recently."""
    return db.execute(
        """
        SELECT COUNT(*)
        FROM recipient_reports
        WHERE recipient_wallet_id = ? AND created_at_ms > ?
        """,
        (recipient_wallet_id, now_ms - REPORT_VALID_DAYS * DAY_MS),
    ).fetchone()[0]
