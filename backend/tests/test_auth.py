
import pytest

from backend.app.auth import (
    LOGIN_BLOCK_SECONDS,
    MAX_LOGIN_ATTEMPTS,
    AuthenticationError,
    LoginBlockedError,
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


def fail_login(username, db_path, times, now=1000):
    for _ in range(times):
        with pytest.raises(AuthenticationError) as caught:
            login_user(username, "IncorrectPassword", db_path, now=now)
        assert not isinstance(caught.value, LoginBlockedError)


def test_login_blocked_even_with_correct_password(db_path):
    register_user(USERNAME, PASSWORD, db_path)
    fail_login(USERNAME, db_path, MAX_LOGIN_ATTEMPTS)

    with pytest.raises(LoginBlockedError) as caught:
        login_user(USERNAME, PASSWORD, db_path, now=1100)

    assert caught.value.retry_after == LOGIN_BLOCK_SECONDS - 100


def test_login_block_ends(db_path):
    register_user(USERNAME, PASSWORD, db_path)
    fail_login(USERNAME, db_path, MAX_LOGIN_ATTEMPTS)

    with pytest.raises(LoginBlockedError):
        login_user(
            USERNAME, PASSWORD, db_path,
            now=1000 + LOGIN_BLOCK_SECONDS - 1,
        )

    assert login_user(
        USERNAME, PASSWORD, db_path, now=1000 + LOGIN_BLOCK_SECONDS
    )


def test_correct_password_clears_failed_attempts(db_path):
    register_user(USERNAME, PASSWORD, db_path)

    for _ in range(2):
        fail_login(USERNAME, db_path, MAX_LOGIN_ATTEMPTS - 1)
        login_user(USERNAME, PASSWORD, db_path, now=1000)


def test_block_ignores_case_and_affects_one_username(db_path):
    register_user(USERNAME, PASSWORD, db_path)
    register_user("other_user", PASSWORD, db_path)
    fail_login(USERNAME.upper(), db_path, MAX_LOGIN_ATTEMPTS)

    with pytest.raises(LoginBlockedError):
        login_user(USERNAME, PASSWORD, db_path, now=1000)

    assert login_user("other_user", PASSWORD, db_path, now=1000)


def test_unknown_username_is_limited_the_same_way(db_path):
    fail_login("nobody_here", db_path, MAX_LOGIN_ATTEMPTS)

    with pytest.raises(LoginBlockedError):
        login_user("nobody_here", PASSWORD, db_path, now=1000)


def test_simultaneous_guesses_cannot_pass_the_limit(db_path):
    from concurrent.futures import ThreadPoolExecutor

    register_user(USERNAME, PASSWORD, db_path)

    def guess(_):
        try:
            login_user(USERNAME, "IncorrectPassword", db_path, now=1000)
        except LoginBlockedError:
            return "blocked"
        except AuthenticationError:
            return "checked"

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(guess, range(16)))

    assert results.count("checked") == MAX_LOGIN_ATTEMPTS
