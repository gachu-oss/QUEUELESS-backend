# QUEUELESS-backend

FastAPI backend for QueueLess, a queue management platform. The database is PostgreSQL hosted on Supabase.

## Tech stack
- FastAPI + Uvicorn
- SQLAlchemy 2.0 + psycopg2 (PostgreSQL / Supabase)
- pydantic-settings for configuration
- pytest + pytest-cov for tests

## Project structure
```
app/
  main.py            # creates the FastAPI app, CORS, registers routers
  core/config.py     # settings loaded from .env
  db/session.py      # database engine, session, get_db dependency
  api/routes/        # endpoint files (health.py, ...)
  models/            # SQLAlchemy models (database tables)
  schemas/           # Pydantic request/response shapes
  services/          # business logic
tests/               # pytest tests
```

## Local setup
```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env     # then fill in DATABASE_URL (see below)
uvicorn app.main:app --reload
```

### Connecting to Supabase
1. Supabase dashboard -> **Connect** (top bar) or **Project Settings -> Database**.
2. Copy the **Session pooler** connection string.
3. Put it in `.env` as `DATABASE_URL`, changing the start to `postgresql+psycopg2://`.
4. If your password has special characters (`@ # / :` ...), URL-encode them.

## Endpoints
| Method | Path | Purpose |
|---|---|---|
| GET | /health | API is running |
| GET | /health/db | API can reach the database (503 if not) |
| GET | /docs, /redoc | Interactive API documentation |

## Tests
```bash
pytest --cov=app --cov-report=term-missing
```

## Contributing
Branch from `main` using `feature/`, `fix/` or `docs/` prefixes, and open a pull request.
Never commit `.env` or any credentials.
