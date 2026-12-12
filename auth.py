"""Registration and login. Passwords are never stored: only a salted scrypt hash."""
import hashlib
import hmac
import os
import re
import sqlite3
from datetime import datetime, timedelta

import config
import database
import srs

MAX_FAILED_LOGINS = 5
LOCK_MINUTES = 5
MIN_PASSWORD = 8
SCRYPT = {"n": 2 ** 14, "r": 8, "p": 1}


class AuthError(Exception):
    """Raised with a message that is safe to show to the student."""


def hash_password(password):
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, dklen=32, **SCRYPT)
    return f"scrypt${SCRYPT['n']}${SCRYPT['r']}${SCRYPT['p']}${salt.hex()}${digest.hex()}"


def verify_password(password, stored):
    try:
        _, n, r, p, salt, digest = stored.split("$")
        check = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt),
                               dklen=len(digest) // 2, n=int(n), r=int(r), p=int(p))
        return hmac.compare_digest(check.hex(), digest)
    except (ValueError, TypeError):
        return False


def register(name, username, email, password, confirm):
    """Create an account and return the new user ID."""
    name, username, email = name.strip(), username.strip().lower(), email.strip().lower()
    if not 1 <= len(name) <= 60:
        raise AuthError("Please enter your name (up to 60 characters).")
    if not re.fullmatch(r"[a-z0-9_.]{3,30}", username):
        raise AuthError("Username must be 3-30 characters: letters, numbers, dot or underscore.")
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise AuthError("That email address does not look right (or leave it empty).")
    if len(password) < MIN_PASSWORD:
        raise AuthError(f"Password must be at least {MIN_PASSWORD} characters.")
    if password != confirm:
        raise AuthError("The two passwords do not match.")
    try:
        return create_user(name, username, email, hash_password(password))
    except sqlite3.IntegrityError as error:
        raise AuthError("That username or email is already registered.") from error


def create_user(name, username, email, password_hash):
    with database.connect() as db:
        # the very first account (whoever sets the app up) becomes the administrator
        role = "student" if db.execute("SELECT 1 FROM users LIMIT 1").fetchone() else "admin"
        return db.execute(
            "INSERT INTO users (name, username, email, password_hash, created_at, role)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (name, username, email, password_hash,
             datetime.now().strftime(srs.FORMAT), role)).lastrowid


def login(username, password, now=None):
    """Return the user row, or raise AuthError. One vague message for every failure."""
    now = now or datetime.now()
    wrong = AuthError("Wrong username or password.")
    with database.connect() as db:
        user = db.execute("SELECT * FROM users WHERE username = ?",
                          (username.strip().lower(),)).fetchone()
        if user is None:
            hash_password(password)  # same waiting time whether or not the user exists
            raise wrong
        if user["locked_until"] and user["locked_until"] > now.strftime(srs.FORMAT):
            raise AuthError(f"Too many wrong attempts. Try again in {LOCK_MINUTES} minutes.")
        if verify_password(password, user["password_hash"]):
            db.execute("UPDATE users SET failed_logins = 0, locked_until = '' WHERE id = ?",
                       (user["id"],))
            return user
        failed = user["failed_logins"] + 1
        locked = ""
        if failed >= MAX_FAILED_LOGINS:
            locked = (now + timedelta(minutes=LOCK_MINUTES)).strftime(srs.FORMAT)
            failed = 0
        db.execute("UPDATE users SET failed_logins = ?, locked_until = ? WHERE id = ?",
                   (failed, locked, user["id"]))
    raise wrong


def get_user(user_id):
    with database.connect() as db:
        return db.execute("SELECT id, name, username, email, role FROM users WHERE id = ?",
                          (user_id,)).fetchone()


def is_admin(user):
    """Administrators: the first account, or anyone listed in ADMIN_USERNAMES in .env."""
    return bool(user) and (user["role"] == "admin" or user["username"] in config.ADMIN_USERNAMES)


def has_users():
    with database.connect() as db:
        return db.execute("SELECT 1 FROM users LIMIT 1").fetchone() is not None
