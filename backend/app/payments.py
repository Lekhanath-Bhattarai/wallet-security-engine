"""The payment flow: assess, then complete, warn or delay.

Low risk completes immediately. Medium risk waits for the user to confirm.
High risk also refuses confirmation until the mandatory delay has passed.
The server decides all of this, so changing the web page cannot skip it.
"""

import json
import time
import uuid

from dataclasses import asdict
from datetime import datetime, timezone

from backend.app.database import DB_PATH, get_db
from backend.app.metadata import extract_transaction_metadata
from backend.app.security_audit import record_assessment
from backend.app.wallet import WalletError, transfer_money_in_db
from engine.risk import RiskLevel, assess_transaction


# An unconfirmed payment cannot be completed after this time.
PAYMENT_EXPIRY_SECONDS = 300


def current_time_ms():
    return time.time_ns() // 1_000_000


def get_owned_payment(db, payment_id, sender_user_id):
    """Find a payment that belongs to this user.

    Someone else's payment gives the same error as one that does not exist.
    """
    payment = db.execute(
        """
        SELECT
            pending_payments.*,
            users.username AS recipient_username
        FROM pending_payments
        JOIN wallets
            ON wallets.id = pending_payments.recipient_wallet_id
        JOIN users
            ON users.id = wallets.user_id
        WHERE pending_payments.id = ?
          AND pending_payments.sender_user_id = ?
        """,
        (payment_id, sender_user_id),
    ).fetchone()

    if payment is None:
        raise WalletError("Pending payment not found")

    return payment


def payment_status(payment):
    """Return the payment details that the web page may see."""
    return {
        "payment_id": payment["id"],
        "status": payment["status"],
        "transaction_id": payment["transaction_id"],
        "amount_paisa": payment["amount_paisa"],
        "risk_score": payment["risk_score"],
        "risk_level": payment["risk_level"],
        "findings": json.loads(payment["findings_json"]),
    }


def initiate_payment(
    sender_user_id,
    recipient_username,
    amount_paisa,
    remarks="",
    db_path=DB_PATH,
    *,
    now_ms=None,
):
    """Assess a new payment and complete it only if the risk is low.

    Tests pass now_ms so that they do not have to wait for real time.
    """
    with get_db(db_path) as db:
        # Take the write lock first, so the payment history cannot change
        # between the risk check and the transfer.
        db.execute("BEGIN IMMEDIATE")

        evaluation_ms = (
            current_time_ms()
            if now_ms is None
            else now_ms
        )

        evaluation_time = datetime.fromtimestamp(
            evaluation_ms / 1000,
            tz=timezone.utc,
        )

        metadata = extract_transaction_metadata(
            db=db,
            sender_user_id=sender_user_id,
            recipient_username=recipient_username,
            amount_paisa=amount_paisa,
            remarks=remarks,
            now=evaluation_time,
        )

        assessment = assess_transaction(metadata)

        findings = [
            asdict(finding)
            for finding in assessment.findings
        ]

        risk_information = {
            "risk_score": assessment.score,
            "risk_level": assessment.level.value,
            "findings": findings,
        }

        recipient = db.execute(
            """
            SELECT wallets.id
            FROM wallets
            JOIN users ON users.id = wallets.user_id
            WHERE users.username = ?
            """,
            (recipient_username.strip().lower(),),
        ).fetchone()

        created_at_ms = (
            current_time_ms()
            if now_ms is None
            else now_ms
        )

        if assessment.level == RiskLevel.LOW:
            result = transfer_money_in_db(
                db,
                sender_user_id,
                recipient_username,
                amount_paisa,
                remarks,
            )

            record_assessment(
                db=db,
                sender_user_id=sender_user_id,
                recipient_wallet_id=recipient["id"],
                amount_paisa=amount_paisa,
                assessment=assessment,
                created_at_ms=created_at_ms,
                transaction_id=result["transaction_id"],
            )

            return {
                **result,
                **risk_information,
                "delay_seconds": 0,
            }

        # Medium or high risk: store the payment without moving any money.
        payment_id = uuid.uuid4().hex
        delay_seconds = assessment.delay_seconds

        if delay_seconds >= PAYMENT_EXPIRY_SECONDS:
            raise WalletError("Invalid payment delay configuration")

        ready_at_ms = (
            created_at_ms + delay_seconds * 1000
        )

        expires_at_ms = (
            created_at_ms + PAYMENT_EXPIRY_SECONDS * 1000
        )

        db.execute(
            """
            INSERT INTO pending_payments (
                id,
                sender_user_id,
                recipient_wallet_id,
                amount_paisa,
                remarks,
                risk_score,
                risk_level,
                findings_json,
                created_at_ms,
                ready_at_ms,
                expires_at_ms
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payment_id,
                sender_user_id,
                recipient["id"],
                amount_paisa,
                remarks,
                assessment.score,
                assessment.level.value,
                json.dumps(findings, ensure_ascii=False),
                created_at_ms,
                ready_at_ms,
                expires_at_ms,
            ),
        )

        record_assessment(
            db=db,
            sender_user_id=sender_user_id,
            recipient_wallet_id=recipient["id"],
            amount_paisa=amount_paisa,
            assessment=assessment,
            created_at_ms=created_at_ms,
            pending_payment_id=payment_id,
        )

        return {
            "payment_id": payment_id,
            "status": "pending",
            "amount_paisa": amount_paisa,
            "recipient_username": recipient_username.strip().lower(),
            **risk_information,
            "delay_seconds": delay_seconds,
            "ready_at_ms": ready_at_ms,
            "expires_at_ms": expires_at_ms,
        }


def confirm_payment(
    sender_user_id,
    payment_id,
    db_path=DB_PATH,
    *,
    now_ms=None,
):
    """Complete a stored payment, if its delay is over and it has not expired."""
    with get_db(db_path) as db:
        db.execute("BEGIN IMMEDIATE")

        if now_ms is None:
            now_ms = current_time_ms()

        payment = get_owned_payment(
            db,
            payment_id,
            sender_user_id,
        )

        # Confirming twice returns the first result and never pays twice.
        if payment["status"] == "completed":
            return payment_status(payment)

        if payment["status"] == "cancelled":
            raise WalletError("Payment has been cancelled")

        if payment["status"] == "expired":
            return payment_status(payment)

        if now_ms >= payment["expires_at_ms"]:
            db.execute(
                """
                UPDATE pending_payments
                SET status = 'expired'
                WHERE id = ?
                """,
                (payment_id,),
            )

            return {
                **payment_status(payment),
                "status": "expired",
            }

        # The mandatory delay, measured with the server's own clock.
        if now_ms < payment["ready_at_ms"]:
            raise WalletError(
                "Mandatory warning delay is still active"
            )

        result = transfer_money_in_db(
            db,
            sender_user_id,
            payment["recipient_username"],
            payment["amount_paisa"],
            payment["remarks"],
        )

        db.execute(
            """
            UPDATE pending_payments
            SET status = 'completed',
                transaction_id = ?
            WHERE id = ?
            """,
            (
                result["transaction_id"],
                payment_id,
            ),
        )

        return {
            **payment_status(payment),
            **result,
        }


def cancel_payment(
    sender_user_id,
    payment_id,
    db_path=DB_PATH,
    *,
    now_ms=None,
):
    """Cancel a stored payment. This is allowed during the delay."""
    with get_db(db_path) as db:
        db.execute("BEGIN IMMEDIATE")

        if now_ms is None:
            now_ms = current_time_ms()

        payment = get_owned_payment(
            db,
            payment_id,
            sender_user_id,
        )

        if payment["status"] == "completed":
            raise WalletError(
                "Completed payment cannot be cancelled"
            )

        if payment["status"] != "pending":
            return payment_status(payment)

        status = (
            "expired"
            if now_ms >= payment["expires_at_ms"]
            else "cancelled"
        )

        db.execute(
            """
            UPDATE pending_payments
            SET status = ?
            WHERE id = ?
            """,
            (status, payment_id),
        )

        return {
            **payment_status(payment),
            "status": status,
        }
