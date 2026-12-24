
from backend.app.database import DB_PATH, get_db


class WalletError(Exception):
    pass


def get_balance(user_id, db_path=DB_PATH):
    with get_db(db_path) as db:
        wallet = db.execute(
            """
            SELECT id, balance_paisa
            FROM wallets
            WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()

        if wallet is None:
            raise WalletError("Wallet not found")

        return dict(wallet)


def transfer_money_in_db(
    db,
    sender_user_id,
    recipient_username,
    amount_paisa,
    remarks="",
):
    if type(amount_paisa) is not int or amount_paisa <= 0:
        raise WalletError("Invalid transaction amount")

    if amount_paisa > 10**12:
        raise WalletError("Transaction amount exceeds simulation limit")

    if not isinstance(remarks, str) or len(remarks) > 250:
        raise WalletError("Invalid payment remarks")

    recipient_username = recipient_username.strip().lower()

    sender = db.execute(
        """
        SELECT id, balance_paisa
        FROM wallets
        WHERE user_id = ?
        """,
        (sender_user_id,),
    ).fetchone()

    recipient = db.execute(
        """
        SELECT wallets.id, wallets.balance_paisa
        FROM wallets
        JOIN users ON users.id = wallets.user_id
        WHERE users.username = ?
        """,
        (recipient_username,),
    ).fetchone()

    if sender is None:
        raise WalletError("Sender wallet not found")

    if recipient is None:
        raise WalletError("Recipient wallet not found")

    if sender["id"] == recipient["id"]:
        raise WalletError("Cannot transfer to your own wallet")

    if sender["balance_paisa"] < amount_paisa:
        raise WalletError("Insufficient balance")

    debit = db.execute(
        """
        UPDATE wallets
        SET balance_paisa = balance_paisa - ?
        WHERE id = ? AND balance_paisa >= ?
        """,
        (amount_paisa, sender["id"], amount_paisa),
    )

    if debit.rowcount != 1:
        raise WalletError("Insufficient balance")

    db.execute(
        """
        UPDATE wallets
        SET balance_paisa = balance_paisa + ?
        WHERE id = ?
        """,
        (amount_paisa, recipient["id"]),
    )

    transaction = db.execute(
        """
        INSERT INTO transactions (
            sender_wallet_id,
            recipient_wallet_id,
            amount_paisa,
            remarks
        )
        VALUES (?, ?, ?, ?)
        """,
        (
            sender["id"],
            recipient["id"],
            amount_paisa,
            remarks,
        ),
    )

    return {
        "transaction_id": transaction.lastrowid,
        "status": "completed",
        "amount_paisa": amount_paisa,
    }


def transfer_money(
    sender_user_id,
    recipient_username,
    amount_paisa,
    remarks="",
    db_path=DB_PATH,
):
    with get_db(db_path) as db:
        db.execute("BEGIN IMMEDIATE")

        return transfer_money_in_db(
            db,
            sender_user_id,
            recipient_username,
            amount_paisa,
            remarks,
        )


def get_transaction_history(user_id, db_path=DB_PATH):
    with get_db(db_path) as db:
        wallet = db.execute(
            "SELECT id FROM wallets WHERE user_id = ?",
            (user_id,),
        ).fetchone()

        if wallet is None:
            raise WalletError("Wallet not found")

        transactions = db.execute(
            """
            SELECT
                transactions.id,
                transactions.amount_paisa,
                transactions.remarks,
                transactions.created_at,
                sender.username AS sender,
                recipient.username AS recipient,
                CASE
                    WHEN transactions.sender_wallet_id = ?
                    THEN 'sent'
                    ELSE 'received'
                END AS direction
            FROM transactions
            JOIN wallets AS sw
                ON sw.id = transactions.sender_wallet_id
            JOIN wallets AS rw
                ON rw.id = transactions.recipient_wallet_id
            JOIN users AS sender ON sender.id = sw.user_id
            JOIN users AS recipient ON recipient.id = rw.user_id
            WHERE transactions.sender_wallet_id = ?
               OR transactions.recipient_wallet_id = ?
            ORDER BY transactions.id DESC
            """,
            (wallet["id"], wallet["id"], wallet["id"]),
        ).fetchall()

        return [dict(transaction) for transaction in transactions]
