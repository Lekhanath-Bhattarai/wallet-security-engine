
from backend.app.auth import login_user
from backend.app.database import get_db
from backend.app.seed import DEMO_ACCOUNTS, seed_demo_accounts
from backend.app.wallet import transfer_money


PASSWORD = "1.@Lekhanath5566"


def test_seed_creates_accounts(tmp_path):
    path = tmp_path / "seed_test.db"

    result = seed_demo_accounts(PASSWORD, path)

    assert len(result["created"]) == 3
    assert result["skipped"] == []

    with get_db(path) as db:
        rows = db.execute(
            """
            SELECT users.username, wallets.balance_paisa
            FROM users
            JOIN wallets ON wallets.user_id = users.id
            """
        ).fetchall()

    balances = {
        row["username"]: row["balance_paisa"]
        for row in rows
    }

    assert balances == DEMO_ACCOUNTS


def test_demo_account_login(tmp_path):
    path = tmp_path / "seed_test.db"

    seed_demo_accounts(PASSWORD, path)

    token = login_user("demo_sender", PASSWORD, path)

    assert token


def test_repeated_seed_preserves_balances(tmp_path):
    path = tmp_path / "seed_test.db"

    seed_demo_accounts(PASSWORD, path)

    with get_db(path) as db:
        sender = db.execute(
            "SELECT id FROM users WHERE username = ?",
            ("demo_sender",),
        ).fetchone()

    transfer_money(
        sender["id"],
        "demo_recipient",
        10000,
        "",
        path,
    )

    result = seed_demo_accounts(PASSWORD, path)

    assert result["created"] == []
    assert len(result["skipped"]) == 3

    with get_db(path) as db:
        wallet = db.execute(
            "SELECT balance_paisa FROM wallets WHERE user_id = ?",
            (sender["id"],),
        ).fetchone()

    assert wallet["balance_paisa"] == 4990000
