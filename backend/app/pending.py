
"""List payments that are still waiting for the user's decision."""

import json
import time


def get_pending_payments(db, user_id, *, now_ms=None):
    """Return this user's unfinished payments, newest first.

    Times are also sent as "milliseconds left", because the clock on the
    user's device may be wrong.
    """
    if now_ms is None:
        now_ms = time.time_ns() // 1_000_000

    rows = db.execute(
        """
        SELECT
            p.id AS payment_id,
            p.amount_paisa,
            p.risk_score,
            p.risk_level,
            p.findings_json,
            p.created_at_ms,
            p.ready_at_ms,
            p.expires_at_ms,
            u.username AS recipient_username

        FROM pending_payments AS p

        JOIN wallets AS w
            ON w.id = p.recipient_wallet_id

        JOIN users AS u
            ON u.id = w.user_id

        WHERE p.sender_user_id = ?
          AND p.status = 'pending'
          AND p.expires_at_ms > ?

        ORDER BY p.created_at_ms DESC

        LIMIT 50
        """,
        (user_id, now_ms),
    ).fetchall()

    payments = []

    for row in rows:
        payments.append({
            "payment_id": row["payment_id"],
            "status": "pending",
            "recipient_username": row["recipient_username"],
            "amount_paisa": row["amount_paisa"],
            "risk_score": row["risk_score"],
            "risk_level": row["risk_level"],
            "findings": json.loads(row["findings_json"]),

            "delay_seconds": (
                row["ready_at_ms"] - row["created_at_ms"]
            ) // 1000,

            "remaining_ms": max(
                0,
                row["ready_at_ms"] - now_ms,
            ),

            "expires_at_ms": row["expires_at_ms"],
            "expires_in_ms": row["expires_at_ms"] - now_ms,
        })

    return payments
