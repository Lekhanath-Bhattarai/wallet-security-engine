"""Create the demonstration accounts. Existing accounts are left alone."""

from getpass import getpass

from backend.app.auth import password_hasher
from backend.app.database import DB_PATH, get_db, init_db


# Opening balances in paisa.
DEMO_ACCOUNTS = {
    "demo_sender": 5000000,
    "demo_recipient": 1000000,
    "demo_merchant": 2500000,
}


def seed_demo_accounts(password, db_path=DB_PATH):
    """Add any missing demo account and report what was created."""
    if not 12 <= len(password) <= 128:
        raise ValueError(
            "Password must contain 12 to 128 characters"
        )

    init_db(db_path)

    created = []
    skipped = []

    with get_db(db_path) as db:
        db.execute("BEGIN IMMEDIATE")

        for username, balance in DEMO_ACCOUNTS.items():
            existing = db.execute(
                "SELECT id FROM users WHERE username = ?",
                (username,),
            ).fetchone()

            if existing is not None:
                skipped.append(username)
                continue

            cursor = db.execute(
                """
                INSERT INTO users (username, password_hash)
                VALUES (?, ?)
                """,
                (username, password_hasher.hash(password)),
            )

            db.execute(
                """
                INSERT INTO wallets (user_id, balance_paisa)
                VALUES (?, ?)
                """,
                (cursor.lastrowid, balance),
            )

            created.append(username)

    return {
        "created": created,
        "skipped": skipped,
    }


if __name__ == "__main__":
    password = getpass("Set demo account password: ")
    confirmation = getpass("Confirm password: ")

    if password != confirmation:
        raise SystemExit("Passwords do not match")

    result = seed_demo_accounts(password)

    print("\nDemo account setup complete.")

    for username in result["created"]:
        balance = DEMO_ACCOUNTS[username] / 100
        print(f"Created: {username} | NPR {balance:,.2f}")

    for username in result["skipped"]:
        print(f"Skipped existing account: {username}")
