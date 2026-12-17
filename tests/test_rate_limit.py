import pytest
from fastapi import HTTPException

from app.core import rate_limit
from app.core.rate_limit import LoginAttempts

LOGIN = "/api/auth/login"


@pytest.fixture()
def account(register):
    register(email="jane@example.com")  # password "secret123"


def wrong(client, email="jane@example.com", headers=None):
    return client.post(LOGIN, json={"email": email, "password": "wrong-password"}, headers=headers or {})


def right(client, email="jane@example.com"):
    return client.post(LOGIN, json={"email": email, "password": "secret123"})


def test_blocked_after_five_wrong_passwords(client, account):
    for _ in range(5):
        assert wrong(client).status_code == 401
    res = wrong(client)
    assert res.status_code == 429
    assert res.json()["detail"]["code"] == "TOO_MANY_ATTEMPTS"
    assert res.json()["detail"]["message"] == "Too many failed login attempts. Try again in 15 minutes."
    assert 0 < int(res.headers["retry-after"]) <= 15 * 60


def test_even_the_right_password_is_refused_while_blocked(client, account):
    for _ in range(5):
        wrong(client)
    assert right(client).status_code == 429


def test_correct_password_clears_the_count(client, account):
    for _ in range(4):
        wrong(client)
    assert right(client).status_code == 200
    for _ in range(4):
        assert wrong(client).status_code == 401  # counting started again
    assert right(client).status_code == 200


def test_email_case_and_spaces_count_as_the_same_account(client, account):
    for email in ["jane@example.com", "JANE@example.com", " Jane@Example.com ", "jane@EXAMPLE.com", "jane@example.com"]:
        wrong(client, email)
    assert right(client).status_code == 429


def test_other_accounts_are_not_affected(client, account, register):
    register(email="other@example.com")
    for _ in range(5):
        wrong(client)
    assert right(client, "other@example.com").status_code == 200


def test_unknown_email_is_also_limited(client):
    for _ in range(5):
        assert wrong(client, "nobody@example.com").status_code == 401
    assert wrong(client, "nobody@example.com").status_code == 429


def test_validation_errors_do_not_count(client, account):
    for _ in range(6):
        assert client.post(LOGIN, json={"email": "jane@example.com"}).status_code == 422
    assert right(client).status_code == 200


def test_block_expires_after_the_window(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(rate_limit.time, "monotonic", lambda: clock[0])
    attempts = LoginAttempts(max_attempts=2, window_seconds=60)
    key = attempts.key("a@example.com", "1.2.3.4")
    attempts.record_failure(key)
    attempts.record_failure(key)
    with pytest.raises(HTTPException) as blocked:
        attempts.check(key)
    assert blocked.value.status_code == 429
    assert blocked.value.detail["message"] == "Too many failed login attempts. Try again in 1 minute."
    clock[0] += 61
    attempts.check(key)  # no error: the failures are older than the window
    assert key not in attempts._failures


def test_same_email_from_another_ip_is_not_blocked(monkeypatch):
    attempts = LoginAttempts(max_attempts=1, window_seconds=60)
    attempts.record_failure(attempts.key("a@example.com", "1.1.1.1"))
    attempts.check(attempts.key("a@example.com", "2.2.2.2"))  # different network: allowed
    with pytest.raises(HTTPException):
        attempts.check(attempts.key("a@example.com", "1.1.1.1"))
