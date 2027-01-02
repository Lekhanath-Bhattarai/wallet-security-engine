"""Collect the facts about a payment that the risk engine needs.

Only the wallet's own records are used. Nothing is read from the user's
phone, messages or screen.
"""

from datetime import datetime, timedelta, timezone

from backend.app.database import DB_PATH, get_db
from backend.app.reports import count_reports
from backend.app.wallet import WalletError
from engine.risk import TransactionMetadata, assess_transaction


def extract_transaction_metadata(
    db,
    sender_user_id,
    recipient_username,
    amount_paisa,
    remarks="",
    *,
    now=None,
):
    """Check the payment and describe it for the risk engine.

    The account age and history come from the database, never from the
    request, so the sender's browser cannot make a payment look safer.
    """
    if type(amount_paisa) is not int or amount_paisa <= 0:
        raise WalletError("Invalid transaction amount")

    if amount_paisa > 10**12:
        raise WalletError("Transaction amount exceeds simulation limit")

    if not isinstance(remarks, str) or len(remarks) > 250:
        raise WalletError("Invalid payment remarks")

    if not isinstance(recipient_username, str):
        raise WalletError("Invalid recipient username")

    recipient_username = recipient_username.strip().lower()

    if now is None:
        now = datetime.now(timezone.utc)

    if now.tzinfo is None:
        raise ValueError("Evaluation time must include a timezone")

    now = now.astimezone(timezone.utc).replace(microsecond=0)

    current_time = now.strftime("%Y-%m-%d %H:%M:%S")

    cutoff_60m = (
        now - timedelta(minutes=60)
    ).strftime("%Y-%m-%d %H:%M:%S")

    cutoff_30d = (
        now - timedelta(days=30)
    ).strftime("%Y-%m-%d %H:%M:%S")

    # Retrieve the authenticated sender's wallet.
    sender = db.execute(
        """
        SELECT id, balance_paisa
        FROM wallets
        WHERE user_id = ?
        """,
        (sender_user_id,),
    ).fetchone()

    if sender is None:
        raise WalletError("Sender wallet not found")

    # Retrieve the recipient's wallet and registration date.
    recipient = db.execute(
        """
        SELECT
            wallets.id AS wallet_id,
            users.created_at AS account_created_at
        FROM wallets
        JOIN users ON users.id = wallets.user_id
        WHERE users.username = ?
        """,
        (recipient_username,),
    ).fetchone()

    if recipient is None:
        raise WalletError("Recipient wallet not found")

    sender_wallet_id = sender["id"]
    recipient_wallet_id = recipient["wallet_id"]

    if sender_wallet_id == recipient_wallet_id:
        raise WalletError("Cannot transfer to your own wallet")

    if sender["balance_paisa"] < amount_paisa:
        raise WalletError("Insufficient balance")

    # Calculate the recipient's account age.
    created_at = datetime.fromisoformat(
        recipient["account_created_at"]
    )

    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    else:
        created_at = created_at.astimezone(timezone.utc)

    if created_at > now:
        raise WalletError("Invalid recipient account creation date")

    recipient_age_days = (now - created_at).days

    # Determine whether the sender has paid this recipient before.
    previous_payment = db.execute(
        """
        SELECT EXISTS (
            SELECT 1
            FROM transactions
            WHERE sender_wallet_id = ?
              AND recipient_wallet_id = ?
              AND created_at <= ?
        ) AS previously_paid
        """,
        (
            sender_wallet_id,
            recipient_wallet_id,
            current_time,
        ),
    ).fetchone()

    first_time_recipient = not bool(
        previous_payment["previously_paid"]
    )

    # Calculate outgoing payment history for the last 30 days.
    history = db.execute(
        """
        SELECT
            COUNT(*) AS outgoing_count_30d,

            COALESCE(
                SUM(amount_paisa),
                0
            ) AS outgoing_total_30d_paisa,

            COALESCE(
                SUM(
                    CASE
                        WHEN created_at >= ? THEN 1
                        ELSE 0
                    END
                ),
                0
            ) AS outgoing_count_60m

        FROM transactions
        WHERE sender_wallet_id = ?
          AND created_at >= ?
          AND created_at <= ?
        """,
        (
            cutoff_60m,
            sender_wallet_id,
            cutoff_30d,
            current_time,
        ),
    ).fetchone()

    # Money already sent to a recipient who was first paid within the last 24
    # hours, so that one large payment to a stranger cannot be hidden by
    # splitting it. Repeat payments to a familiar shop are not added up.
    cutoff_24h = (
        now - timedelta(hours=24)
    ).strftime("%Y-%m-%d %H:%M:%S")

    recent_to_recipient = db.execute(
        """
        SELECT
            SUM(amount_paisa) AS total_paisa,
            MIN(created_at) AS first_paid_at
        FROM transactions
        WHERE sender_wallet_id = ?
          AND recipient_wallet_id = ?
          AND created_at <= ?
        """,
        (
            sender_wallet_id,
            recipient_wallet_id,
            current_time,
        ),
    ).fetchone()

    new_recipient_total = 0

    if (
        recent_to_recipient["first_paid_at"] is not None
        and recent_to_recipient["first_paid_at"] >= cutoff_24h
    ):
        new_recipient_total = recent_to_recipient["total_paisa"]

    return TransactionMetadata(
        amount_minor=amount_paisa,
        recipient_age_days=recipient_age_days,
        first_time_recipient=first_time_recipient,
        outgoing_count_60m=history["outgoing_count_60m"],
        outgoing_count_30d=history["outgoing_count_30d"],
        outgoing_total_30d_minor=history[
            "outgoing_total_30d_paisa"
        ],
        remarks=remarks,
        new_recipient_total_24h_minor=new_recipient_total,
        recipient_reports=count_reports(
            db,
            recipient_wallet_id,
            int(now.timestamp() * 1000),
        ),
    )


def assess_wallet_payment(
    sender_user_id,
    recipient_username,
    amount_paisa,
    remarks="",
    db_path=DB_PATH,
    *,
    now=None,
):
    """Assess a payment without sending it or saving anything."""
    with get_db(db_path) as db:
        db.execute("BEGIN")

        metadata = extract_transaction_metadata(
            db=db,
            sender_user_id=sender_user_id,
            recipient_username=recipient_username,
            amount_paisa=amount_paisa,
            remarks=remarks,
            now=now,
        )

        return assess_transaction(metadata)
