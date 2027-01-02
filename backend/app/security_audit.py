"""Record every risk decision and summarise them for the Security Centre."""

import json
import time

from dataclasses import asdict


SECURITY_ASSESSMENTS_SCHEMA = """
    CREATE TABLE IF NOT EXISTS security_assessments (
        id INTEGER PRIMARY KEY,

        sender_user_id INTEGER NOT NULL,
        recipient_wallet_id INTEGER NOT NULL,

        amount_paisa INTEGER NOT NULL
            CHECK (amount_paisa > 0),

        risk_score INTEGER NOT NULL
            CHECK (risk_score BETWEEN 0 AND 100),

        risk_level TEXT NOT NULL
            CHECK (risk_level IN ('low', 'medium', 'high')),

        findings_json TEXT NOT NULL,

        created_at_ms INTEGER NOT NULL,

        pending_payment_id TEXT UNIQUE,
        transaction_id INTEGER UNIQUE,

        CHECK (
            (
                risk_level = 'low'
                AND transaction_id IS NOT NULL
                AND pending_payment_id IS NULL
            )
            OR
            (
                risk_level IN ('medium', 'high')
                AND pending_payment_id IS NOT NULL
                AND transaction_id IS NULL
            )
        ),

        FOREIGN KEY (sender_user_id) REFERENCES users(id),

        FOREIGN KEY (recipient_wallet_id)
            REFERENCES wallets(id),

        FOREIGN KEY (pending_payment_id)
            REFERENCES pending_payments(id),

        FOREIGN KEY (transaction_id)
            REFERENCES transactions(id)
    );

    CREATE INDEX IF NOT EXISTS idx_security_assessments_sender
    ON security_assessments(sender_user_id, created_at_ms);
"""


def init_security_schema(db):
    """Create the audit table.

    Its CHECK allows only two cases: a low-risk payment linked to its
    transaction, or a riskier one linked to its pending payment.
    """
    db.executescript(SECURITY_ASSESSMENTS_SCHEMA)


def record_assessment(
    db,
    sender_user_id,
    recipient_wallet_id,
    amount_paisa,
    assessment,
    created_at_ms,
    *,
    pending_payment_id=None,
    transaction_id=None,
):
    """Save a decision in the same database transaction as the payment.

    A payment therefore cannot exist without its security record.
    """
    findings = [
        asdict(finding)
        for finding in assessment.findings
    ]

    db.execute(
        """
        INSERT INTO security_assessments (
            sender_user_id,
            recipient_wallet_id,
            amount_paisa,
            risk_score,
            risk_level,
            findings_json,
            created_at_ms,
            pending_payment_id,
            transaction_id
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            sender_user_id,
            recipient_wallet_id,
            amount_paisa,
            assessment.score,
            assessment.level.value,
            json.dumps(findings, ensure_ascii=False),
            created_at_ms,
            pending_payment_id,
            transaction_id,
        ),
    )


def get_security_overview(db, user_id, *, now_ms=None):
    """Return totals and the 50 most recent decisions for one user."""
    if now_ms is None:
        now_ms = time.time_ns() // 1_000_000

    # A pending payment past its time limit is shown as expired, even if
    # nobody has tried to confirm it since.
    status_query = """
        WITH assessment_records AS (
            SELECT
                a.id,
                a.amount_paisa,
                a.risk_score,
                a.risk_level,
                a.findings_json,
                a.created_at_ms,
                a.pending_payment_id,

                COALESCE(
                    a.transaction_id,
                    p.transaction_id
                ) AS transaction_id,

                u.username AS recipient_username,

                EXISTS (
                    SELECT 1
                    FROM recipient_reports AS r
                    WHERE r.recipient_wallet_id = a.recipient_wallet_id
                      AND r.reporter_user_id = a.sender_user_id
                ) AS reported,

                CASE
                    WHEN p.status = 'pending'
                        AND p.expires_at_ms <= ?
                    THEN 'expired'

                    ELSE COALESCE(p.status, 'completed')
                END AS status

            FROM security_assessments AS a

            JOIN wallets AS w
                ON w.id = a.recipient_wallet_id

            JOIN users AS u
                ON u.id = w.user_id

            LEFT JOIN pending_payments AS p
                ON p.id = a.pending_payment_id

            WHERE a.sender_user_id = ?
        )
    """

    parameters = (now_ms, user_id)

    groups = db.execute(
        status_query + """
            SELECT
                risk_level,
                status,
                COUNT(*) AS total

            FROM assessment_records

            GROUP BY risk_level, status
        """,
        parameters,
    ).fetchall()

    statistics = {
        "total_assessed": 0,
        "low_risk": 0,
        "medium_risk": 0,
        "high_risk": 0,
        "mandatory_delays_required": 0,
        "completed": 0,
        "cancelled": 0,
        "expired": 0,
        "pending": 0,
    }

    for group in groups:
        count = group["total"]

        statistics["total_assessed"] += count
        statistics[f"{group['risk_level']}_risk"] += count
        statistics[group["status"]] += count

        if group["risk_level"] == "high":
            statistics["mandatory_delays_required"] += count

    rows = db.execute(
        status_query + """
            SELECT *
            FROM assessment_records
            ORDER BY created_at_ms DESC, id DESC
            LIMIT 50
        """,
        parameters,
    ).fetchall()

    assessments = []

    for row in rows:
        record = dict(row)
        record["reported"] = bool(record["reported"])

        record["findings"] = json.loads(
            record.pop("findings_json")
        )

        assessments.append(record)

    return {
        "statistics": statistics,
        "assessments": assessments,
    }
