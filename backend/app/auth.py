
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


class AuthenticationError(Exception):
    pass


def hash_token(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def register_user(username, password, db_path=DB_PATH):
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


def login_user(username, password, db_path=DB_PATH):
    username = username.strip().lower()

    if len(password) > 128:
        raise AuthenticationError("Invalid credentials")

    with get_db(db_path) as db:
        user = db.execute(
            "SELECT id, password_hash FROM users WHERE username = ?",
            (username,),
        ).fetchone()

        if user is None:
            raise AuthenticationError("Invalid credentials")

        try:
            password_hasher.verify(user["password_hash"], password)
        except VerificationError as exc:
            raise AuthenticationError("Invalid credentials") from exc

        token = secrets.token_urlsafe(32)
        expires_at = int(time.time()) + SESSION_DURATION

        db.execute(
            """
            INSERT INTO sessions (token_hash, user_id, expires_at)
            VALUES (?, ?, ?)
            """,
            (hash_token(token), user["id"], expires_at),
        )

        return token


def get_authenticated_user(token, db_path=DB_PATH):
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
    with get_db(db_path) as db:
        db.execute(
            "DELETE FROM sessions WHERE token_hash = ?",
            (hash_token(token),),
        )
