"""Authentication helpers for ChatGPT Android API."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Optional

import httpx

FIREBASE_AUTH_BASE = "https://identitytoolkit.googleapis.com/v1"

TOKEN_CACHE_FILE = Path.home() / ".chatgpt_token.json"


class ChatGPTAuth:
    """Handles Firebase Auth login and token caching for ChatGPT Android API."""

    def __init__(self, api_key: Optional[str] = None, cache_file: Path | str = TOKEN_CACHE_FILE) -> None:
        self.api_key = os.getenv("CHATGPT_FIREBASE_API_KEY", "") if api_key is None else api_key
        self.cache_file = Path(cache_file)

    def get_cached_token(self) -> Optional[str]:
        """Return cached ID token if still valid."""
        if not self.cache_file.exists():
            return None
        try:
            with open(self.cache_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            expires_at = data.get("expires_at", 0)
            if time.time() < expires_at - 300:
                return data.get("id_token")
            # Try refresh
            refresh_token = data.get("refresh_token")
            if refresh_token:
                return self.refresh_id_token(refresh_token)
        except Exception:
            pass
        return None

    def refresh_id_token(self, refresh_token: str) -> Optional[str]:
        """Exchange Firebase refresh token for a fresh ID token."""
        url = f"https://securetoken.googleapis.com/v1/token?key={self.api_key}"
        try:
            resp = httpx.post(
                url,
                data={"grant_type": "refresh_token", "refresh_token": refresh_token},
                timeout=15.0,
            )
            if resp.status_code == 200:
                data = resp.json()
                id_token = data["id_token"]
                self._save_token(id_token, data.get("refresh_token", refresh_token))
                return id_token
        except Exception:
            pass
        return None

    def _save_token(self, id_token: str, refresh_token: Optional[str] = None) -> None:
        """Persist token to disk cache."""
        try:
            self.cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_data = {
                "id_token": id_token,
                "refresh_token": refresh_token,
                "expires_at": time.time() + 3600,
            }
            with open(self.cache_file, "w", encoding="utf-8") as f:
                json.dump(cache_data, f)
            try:
                os.chmod(self.cache_file, 0o600)
            except OSError:
                pass
        except OSError:
            pass

    def sign_in_anonymous(self) -> Optional[str]:
        """Create an anonymous Firebase session and return ID token."""
        url = f"{FIREBASE_AUTH_BASE}/accounts:signUp?key={self.api_key}"
        try:
            resp = httpx.post(
                url,
                json={"returnSecureToken": True},
                timeout=15.0,
            )
            if resp.status_code == 200:
                data = resp.json()
                id_token = data.get("idToken")
                if id_token:
                    self._save_token(id_token, data.get("refreshToken"))
                    return id_token
        except Exception:
            pass
        return None

    def sign_in_password(self, email: str, password: str) -> Optional[str]:
        """Sign in with email/password via Firebase Auth."""
        url = f"{FIREBASE_AUTH_BASE}/accounts:signInWithPassword?key={self.api_key}"
        try:
            resp = httpx.post(
                url,
                json={"email": email, "password": password, "returnSecureToken": True},
                timeout=15.0,
            )
            if resp.status_code == 200:
                data = resp.json()
                id_token = data.get("idToken")
                if id_token:
                    self._save_token(id_token, data.get("refreshToken"))
                    return id_token
        except Exception:
            pass
        return None

    def ensure_token(self) -> str:
        """Get a valid ID token, creating one if needed."""
        token = self.get_cached_token()
        if token:
            return token

        if not self.api_key:
            raise RuntimeError("Missing CHATGPT_FIREBASE_API_KEY environment variable")

        token = self.sign_in_anonymous()
        if token:
            return token

        raise RuntimeError("Unable to obtain Firebase auth token. No network or Firebase disabled?")
