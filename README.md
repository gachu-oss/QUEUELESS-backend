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
| POST | /api/auth/register | Create account (email + password) |
| POST | /api/auth/login | Sign in with email + password |
| POST | /api/auth/google | Sign in / sign up with Google |
| GET | /api/auth/me | Current user (needs token) |

## Authentication
The API issues its own JWT. Send it on protected requests as `Authorization: Bearer <access_token>`.

**Roles:** `CUSTOMER`, `STAFF` (counter staff), `ADMIN` (organisation admin).

**Register** `POST /api/auth/register`
```json
{ "full_name": "Jane Doe", "email": "jane@example.com", "role": "CUSTOMER",
  "password": "secret123", "confirm_password": "secret123" }
```
Password: 6-72 characters. `role` defaults to `CUSTOMER`. `confirm_password` is optional.

**Login** `POST /api/auth/login`: `{ "email": "...", "password": "..." }`

**Google** `POST /api/auth/google`: `{ "id_token": "<Google credential>", "role": "CUSTOMER" }`
The frontend gets `id_token` from the Google Sign-In button. `role` is only used the first time
that Google account signs up. A Google sign-in with the same email as an existing account links to it.

**Success response** (register, login, google):
```json
{ "access_token": "eyJ...", "token_type": "bearer",
  "user": { "id": "uuid", "full_name": "Jane Doe", "email": "jane@example.com",
            "role": "CUSTOMER", "phone": null, "created_at": "..." } }
```

**Errors** use `{"detail": {"code": "...", "message": "..."}}`:
| Status | Code |
|---|---|
| 409 | EMAIL_ALREADY_REGISTERED |
| 401 | INVALID_CREDENTIALS, NOT_AUTHENTICATED, INVALID_TOKEN, TOKEN_EXPIRED, INVALID_GOOGLE_TOKEN, GOOGLE_EMAIL_NOT_VERIFIED |
| 422 | Validation error (bad email, short password, passwords do not match, unknown role) |

### Database change
`sql/001_auth_profiles.sql` adds `email`, `password_hash`, `google_id` and `role` to `profiles`
and removes its dependency on Supabase's `auth.users`. It has already been applied to the shared Supabase project.

## Tests
```bash
pytest --cov=app --cov-report=term-missing
```

## Contributing
Branch from `main` using `feature/`, `fix/` or `docs/` prefixes, and open a pull request.
Never commit `.env` or any credentials.
