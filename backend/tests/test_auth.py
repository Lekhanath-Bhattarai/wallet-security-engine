
import pytest

from backend.app.auth import (
    AuthenticationError,
    get_authenticated_user,
    hash_token,
    login_user,
    logout_user,
    register_user,
)
from backend.app.database import get_db, init_db


USERNAME = "demo_user"
PASSWORD = "TestPassword123!"


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "auth_test.db"
    init_db(path)
    return path


def test_registration(db_path):
    user_id = register_user(USERNAME, PASSWORD, db_path)

    with get_db(db_path) as db:
        user = db.execute(
            "SELECT * FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()

        wallet = db.execute(
            "SELECT * FROM wallets WHERE user_id = ?",
            (user_id,),
        ).fetchone()

    assert user["username"] == USERNAME
    assert user["password_hash"] != PASSWORD
    assert wallet["balance_paisa"] == 0


def test_duplicate_registration_rejected(db_path):
    register_user(USERNAME, PASSWORD, db_path)

    with pytest.raises(ValueError):
        register_user(USERNAME, PASSWORD, db_path)


def test_short_password_rejected(db_path):
    with pytest.raises(ValueError):
        register_user(USERNAME, "short", db_path)


def test_successful_login(db_path):
    register_user(USERNAME, PASSWORD, db_path)

    token = login_user(USERNAME, PASSWORD, db_path)
    user = get_authenticated_user(token, db_path)

    assert user["username"] == USERNAME


def test_incorrect_password_rejected(db_path):
    register_user(USERNAME, PASSWORD, db_path)

    with pytest.raises(AuthenticationError):
        login_user(USERNAME, "IncorrectPassword", db_path)


def test_invalid_session_rejected(db_path):
    with pytest.raises(AuthenticationError):
        get_authenticated_user("invalid-token", db_path)


def test_expired_session_rejected(db_path):
    register_user(USERNAME, PASSWORD, db_path)
    token = login_user(USERNAME, PASSWORD, db_path)

    with get_db(db_path) as db:
        db.execute(
            "UPDATE sessions SET expires_at = 0 WHERE token_hash = ?",
            (hash_token(token),),
        )

    with pytest.raises(AuthenticationError):
        get_authenticated_user(token, db_path)


def test_logout(db_path):
    register_user(USERNAME, PASSWORD, db_path)
    token = login_user(USERNAME, PASSWORD, db_path)

    logout_user(token, db_path)

    with pytest.raises(AuthenticationError):
        get_authenticated_user(token, db_path)
