from sqlalchemy import NullPool

from app.db import session
from app.main import app


def test_warm_up_runs_at_startup():
    assert session.warm_up_pool in app.router.on_startup


def test_engine_options_set_pool_and_timeout_for_postgres_only():
    assert session._engine_options(False) == {}
    pg = session._engine_options(True)
    assert pg["pool_size"] == 5
    assert pg["max_overflow"] == 2
    assert pg["connect_args"]["connect_timeout"] == 10


def test_engine_options_use_null_pool_and_ssl_on_serverless():
    pg = session._engine_options(True, is_serverless=True, url="postgresql+psycopg2://u:p@host:6543/postgres")
    assert pg["poolclass"] is NullPool
    assert "pool_size" not in pg
    assert pg["connect_args"] == {"connect_timeout": 10, "sslmode": "require"}

    explicit = session._engine_options(
        True, is_serverless=True, url="postgresql+psycopg2://u:p@host:6543/postgres?sslmode=verify-full"
    )
    assert "sslmode" not in explicit["connect_args"]


def test_warm_up_does_nothing_without_postgres(monkeypatch):
    started = []
    monkeypatch.setattr(session.threading.Thread, "start", lambda self: started.append(self))
    monkeypatch.setattr(session, "_is_postgres", False)
    session.warm_up_pool()
    assert started == []


def test_warm_up_does_nothing_on_serverless(monkeypatch):
    started = []
    monkeypatch.setattr(session.threading.Thread, "start", lambda self: started.append(self))
    monkeypatch.setattr(session, "_is_postgres", True)
    monkeypatch.setattr(session, "_is_serverless", True)
    session.warm_up_pool()
    assert started == []


def test_warm_up_opens_and_returns_connections(monkeypatch):
    class FakeConnection:
        closed = False

        def close(self):
            self.closed = True

    made = []

    def fake_connect():
        made.append(FakeConnection())
        return made[-1]

    monkeypatch.setattr(session, "_is_postgres", True)
    monkeypatch.setattr(session, "_is_serverless", False)
    monkeypatch.setattr(session.engine, "connect", fake_connect)
    threads = []
    real_start = session.threading.Thread.start

    def start_and_track(self):
        threads.append(self)
        real_start(self)

    monkeypatch.setattr(session.threading.Thread, "start", start_and_track)
    session.warm_up_pool(connections=2)
    threads[0].join(timeout=5)
    assert len(made) == 2 and all(c.closed for c in made)
