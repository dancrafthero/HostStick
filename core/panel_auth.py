#!/usr/bin/env python3
"""Panel remote-access password (for panel access that does not come from the
LAN).

The host sets a password when configuring online networking. It gates the
panel entry that the tunnel agent exposes to the internet (loopback port
64003); local and LAN access stay open. Password is stored PBKDF2-SHA256
hashed; the session credential is an HMAC-signed, expiring token.
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PATH = ROOT / "config" / "panel.json"

ITERATIONS = 200_000
# Remote-panel session lifetime. The cookie is a *session* cookie (no
# Max-Age), so it is dropped when the browser closes; this TTL is just a hard
# cap so a long-lived/restored session still re-prompts for the password.
TOKEN_TTL_SECONDS = 12 * 3600


class PanelAuthError(Exception):
    pass


class PanelAuth:
    def __init__(self, path=None):
        self.path = Path(path) if path else DEFAULT_PATH

    # ---------------------------------------------------------
    # Storage
    # ---------------------------------------------------------

    def _load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, ValueError):
            pass
        return {}

    def _save(self, data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, self.path)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    def _secret(self, data):
        secret = data.get("secret")
        if not secret:
            secret = base64.b64encode(secrets.token_bytes(32)).decode()
            data["secret"] = secret
            self._save(data)
        return base64.b64decode(secret)

    # ---------------------------------------------------------
    # Password
    # ---------------------------------------------------------

    def has_password(self):
        return bool(self._load().get("password"))

    def lan_requires_password(self):
        """Whether LAN (non-loopback) panel access needs the password."""
        return bool(self._load().get("lan_requires_password"))

    def set_lan_requires_password(self, required):
        data = self._load()
        data["lan_requires_password"] = bool(required)
        self._save(data)
        return data["lan_requires_password"]

    def set_password(self, password):
        password = str(password or "")
        if len(password) < 6:
            raise PanelAuthError("Password must be at least 6 characters.")
        salt = secrets.token_bytes(16)
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, ITERATIONS
        )
        data = self._load()
        data["password"] = {
            "salt": base64.b64encode(salt).decode(),
            "hash": base64.b64encode(digest).decode(),
            "iterations": ITERATIONS,
        }
        self._save(data)

    def verify(self, password):
        data = self._load()
        record = data.get("password")
        if not record:
            return False
        try:
            salt = base64.b64decode(record["salt"])
            expected = base64.b64decode(record["hash"])
            iterations = int(record.get("iterations", ITERATIONS))
        except (KeyError, ValueError, TypeError):
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", str(password or "").encode("utf-8"), salt, iterations
        )
        return hmac.compare_digest(digest, expected)

    # ---------------------------------------------------------
    # Session tokens
    # ---------------------------------------------------------

    def mint_token(self, ttl=TOKEN_TTL_SECONDS):
        data = self._load()
        secret = self._secret(data)
        payload = base64.urlsafe_b64encode(
            json.dumps({"exp": int(time.time()) + int(ttl)}).encode()
        ).decode()
        sig = hmac.new(secret, payload.encode(), hashlib.sha256).hexdigest()
        return f"{payload}.{sig}"

    def verify_token(self, token):
        if not token or "." not in token:
            return False
        payload, _, sig = str(token).partition(".")
        data = self._load()
        if not data.get("secret"):
            return False
        secret = base64.b64decode(data["secret"])
        expected = hmac.new(secret, payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, sig):
            return False
        try:
            claims = json.loads(base64.urlsafe_b64decode(payload.encode()))
        except (ValueError, TypeError):
            return False
        return int(claims.get("exp", 0)) >= int(time.time())


__all__ = ["PanelAuth", "PanelAuthError", "DEFAULT_PATH"]
