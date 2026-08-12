"""
auth.py — Simple local username/password authentication.

Credentials are stored in users.json (git-ignored) as PBKDF2-SHA256 hashes
with a random per-user salt -- no plaintext password is ever written to disk.
This is appropriate for a personal project or small group, not a replacement
for a production identity provider.
"""
import hashlib
import json
import os
import re
import threading
from datetime import datetime, timezone

import config

PBKDF2_ITERATIONS = 260_000  # OWASP-recommended minimum for PBKDF2-SHA256, as of this writing
USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9_-]+$")  # safe for use as a filesystem folder name too

_lock = threading.Lock()  # guards read-modify-write of users.json against concurrent signups


def _load_users() -> dict:
    if not config.USERS_FILE.exists():
        return {}
    with open(config.USERS_FILE, "r") as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            return {}


def _save_users(users: dict):
    with open(config.USERS_FILE, "w") as f:
        json.dump(users, f, indent=2)


def _hash_password(password: str, salt: bytes = None) -> tuple[str, str]:
    if salt is None:
        salt = os.urandom(16)
    pw_hash = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return pw_hash.hex(), salt.hex()


def user_exists(username: str) -> bool:
    return username.strip().lower() in _load_users()


def create_user(username: str, password: str) -> dict:
    """Create a new account. Returns {"status": "ok"} or {"status": "error", "reason": "..."}."""
    username_key = username.strip().lower()

    if not username_key:
        return {"status": "error", "reason": "Username can't be empty."}
    if len(username_key) < 3:
        return {"status": "error", "reason": "Username must be at least 3 characters."}
    if len(username_key) > 30:
        return {"status": "error", "reason": "Username must be 30 characters or fewer."}
    if not USERNAME_PATTERN.match(username_key):
        return {"status": "error", "reason": "Username can only contain letters, numbers, underscores, and hyphens."}
    if not password:
        return {"status": "error", "reason": "Password can't be empty."}
    if len(password) < 6:
        return {"status": "error", "reason": "Password must be at least 6 characters."}

    with _lock:
        users = _load_users()
        if username_key in users:
            return {"status": "error", "reason": "That username is already taken. Try logging in instead."}

        pw_hash, salt = _hash_password(password)
        users[username_key] = {
            "display_name": username.strip(),
            "password_hash": pw_hash,
            "salt": salt,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        _save_users(users)

    return {"status": "ok", "username": username_key}


def authenticate(username: str, password: str) -> dict:
    """Check a username/password pair.

    Returns one of:
      {"status": "ok", "username": ..., "display_name": ...}
      {"status": "no_account"}       -- username not found, distinct from a wrong password
      {"status": "wrong_password"}
      {"status": "error", "reason": "..."} -- empty input
    """
    username_key = username.strip().lower()
    if not username_key or not password:
        return {"status": "error", "reason": "Enter both a username and a password."}

    users = _load_users()
    record = users.get(username_key)
    if record is None:
        return {"status": "no_account"}

    salt = bytes.fromhex(record["salt"])
    pw_hash, _ = _hash_password(password, salt)
    if pw_hash != record["password_hash"]:
        return {"status": "wrong_password"}

    return {"status": "ok", "username": username_key, "display_name": record.get("display_name", username_key)}
