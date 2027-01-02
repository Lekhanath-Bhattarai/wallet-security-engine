"""Accounts, passwords, login limits and sessions."""

import hashlib
import re
import secrets
import sqlite3
import time

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

from backend.app.database import DB_PATH, get_db

password_hasher = PasswordHasher()
SESSION_DURATION = 3600

# Five wrong passwords block that username for five minutes. This slows
# password guessing. The cost is that a stranger can briefly block someone
# else's login, so the block is short and ends by itself.
MAX_LOGIN_ATTEMPTS = 5
LOGIN_BLOCK_SECONDS = 300

# Checked when the username does not exist, so that an unknown username
# takes as long to refuse as a wrong password.
UNKNOWN_USER_HASH = password_hasher.hash(secrets.token_urlsafe(32))


class AuthenticationError(Exception):
    """The username, password or session was not accepted."""


class LoginBlockedError(AuthenticationError):
    """Too many wrong passwords were entered for this username."""

    def __init__(self, retry_after):
        super().__init__("Too many login attempts")
        self.retry_after = retry_after


def hash_token(token):
    """Only this hash is stored, so a stolen database has no usable tokens."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def register_user(username, password, db_path=DB_PATH):
    """Create a user and an empty wallet together, or neither."""
    username = username.strip().lower()

    if not re.fullmatch(r"[a-z0-9_]{3,32}", username):
        raise ValueError("Invalid username")

    if not 12 <= len(password) <= 128:
        raise ValueError("Password must contain 12 to 128 characters")

    password_hash = password_hasher.hash(password)

    try:
        with get_db(db_path) as db:
            cursor = db.execute(
                """
                INSERT INTO users (username, password_hash)
                VALUES (?, ?)
                """,
                (username, password_hash),
            )

            user_id = cursor.lastrowid

            db.execute(
                """
                INSERT INTO wallets (user_id, balance_paisa)
                VALUES (?, 0)
                """,
                (user_id,),
            )

            return user_id

    except sqlite3.IntegrityError as exc:
        raise ValueError("Unable to register user") from exc


def count_login_attempt(username, db_path, now):
    """Count this attempt, or refuse it if the username is blocked.

    The attempt is saved before the password is checked. Otherwise many
    guesses sent at the same moment could all pass the limit.
    """
    with get_db(db_path) as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "DELETE FROM login_attempts WHERE expires_at <= ?",
            (now,),
        )

        row = db.execute(
            """
            SELECT attempts, expires_at
            FROM login_attempts
            WHERE username = ?
            """,
            (username,),
        ).fetchone()

        if row is not None and row["attempts"] >= MAX_LOGIN_ATTEMPTS:
            raise LoginBlockedError(row["expires_at"] - now)

        db.execute(
            """
            INSERT INTO login_attempts (username, attempts, expires_at)
            VALUES (?, 1, ?)
            ON CONFLICT (username) DO UPDATE
            SET attempts = attempts + 1,
                expires_at = excluded.expires_at
            """,
            (username, now + LOGIN_BLOCK_SECONDS),
        )


def login_user(username, password, db_path=DB_PATH, *, now=None):
    """Check the password and return a new session token."""
    now = int(time.time()) if now is None else now
    username = username.strip().lower()

    if len(password) > 128:
        raise AuthenticationError("Invalid credentials")

    count_login_attempt(username, db_path, now)

    with get_db(db_path) as db:
        user = db.execute(
            "SELECT id, password_hash FROM users WHERE username = ?",
            (username,),
        ).fetchone()

        stored_hash = (
            UNKNOWN_USER_HASH if user is None else user["password_hash"]
        )

        try:
            password_hasher.verify(stored_hash, password)
        except VerificationError as exc:
            raise AuthenticationError("Invalid credentials") from exc

        if user is None:
            raise AuthenticationError("Invalid credentials")

        # A correct password clears the earlier wrong ones.
        db.execute(
            "DELETE FROM login_attempts WHERE username = ?",
            (username,),
        )

        token = secrets.token_urlsafe(32)
        expires_at = now + SESSION_DURATION

        db.execute(
            """
            INSERT INTO sessions (token_hash, user_id, expires_at)
            VALUES (?, ?, ?)
            """,
            (hash_token(token), user["id"], expires_at),
        )

        return token


def get_authenticated_user(token, db_path=DB_PATH):
    """Return the user who owns this token, if it has not expired."""
    with get_db(db_path) as db:
        user = db.execute(
            """
            SELECT users.id, users.username
            FROM sessions
            JOIN users ON users.id = sessions.user_id
            WHERE sessions.token_hash = ?
            AND sessions.expires_at > ?
            """,
            (hash_token(token), int(time.time())),
        ).fetchone()

        if user is None:
            raise AuthenticationError("Invalid or expired session")

        return dict(user)


def logout_user(token, db_path=DB_PATH):
    """Delete the session, so the token stops working immediately."""
    with get_db(db_path) as db:
        db.execute(
            "DELETE FROM sessions WHERE token_hash = ?",
            (hash_token(token),),
        )
