"""
Brute-force protection for password login.

After LOGIN_MAX_ATTEMPTS wrong passwords for one email from one IP address, that pair is blocked for
LOGIN_LOCKOUT_MINUTES (429 TOO_MANY_ATTEMPTS). A correct password clears the count. Counting per
email AND IP means someone elsewhere cannot lock a real user out of their account.

Kept in memory: fine for one server process (Render's single instance). Restarting the server clears it.
"""

import math
import threading
import time

from app.core.config import settings
from app.core.errors import api_error


class LoginAttempts:
    def __init__(self, max_attempts: int, window_seconds: int):
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._failures: dict[tuple[str, str], list[float]] = {}
        self._lock = threading.Lock()  # FastAPI runs sync routes in a thread pool

    @staticmethod
    def key(email: str, ip: str | None) -> tuple[str, str]:
        return email.strip().lower(), ip or "unknown"

    def _recent(self, key: tuple[str, str], now: float) -> list[float]:
        """Failures inside the window; older ones are dropped."""
        recent = [t for t in self._failures.get(key, []) if now - t < self.window_seconds]
        if recent:
            self._failures[key] = recent
        else:
            self._failures.pop(key, None)
        return recent

    def check(self, key: tuple[str, str]) -> None:
        """Raise 429 if this email + IP has too many recent failures."""
        with self._lock:
            now = time.monotonic()
            recent = self._recent(key, now)
            if len(recent) >= self.max_attempts:
                wait = math.ceil(self.window_seconds - (now - recent[0]))
                minutes = math.ceil(wait / 60)
                raise api_error(
                    429,
                    "TOO_MANY_ATTEMPTS",
                    f"Too many failed login attempts. Try again in {minutes} minute{'s' if minutes != 1 else ''}.",
                    {"Retry-After": str(wait)},
                )

    def record_failure(self, key: tuple[str, str]) -> None:
        with self._lock:
            now = time.monotonic()
            self._failures[key] = [*self._recent(key, now), now]

    def reset(self, key: tuple[str, str]) -> None:
        with self._lock:
            self._failures.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._failures.clear()


login_attempts = LoginAttempts(settings.LOGIN_MAX_ATTEMPTS, settings.LOGIN_LOCKOUT_MINUTES * 60)
