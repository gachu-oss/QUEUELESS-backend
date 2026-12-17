from app.db import session
from app.main import app


def test_warm_up_runs_at_startup():
    assert session.warm_up_pool in app.router.on_startup


def test_warm_up_does_nothing_without_postgres(monkeypatch):
    started = []
    monkeypatch.setattr(session.threading.Thread, "start", lambda self: started.append(self))
    monkeypatch.setattr(session, "_is_postgres", False)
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
