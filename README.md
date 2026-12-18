# QUEUELESS-backend

FastAPI backend for QueueLess, a queue management platform. The database is PostgreSQL hosted on Supabase.

Customers join a service's queue from their phone and get a digital ticket (e.g. `GC-004`) with their live
position and estimated wait. Staff call the next customer to their counter and move tickets through
`WAITING -> CALLED -> SERVING -> COMPLETED`. Admins manage their organisation's services, counters and staff,
and see today's numbers.

| | |
|---|---|
| Frontend repository | [gachu-oss/QUEUELESS-frontEnd](https://github.com/gachu-oss/QUEUELESS-frontEnd) (React + Vite) |
| API docs | `/docs` (Swagger) and `/redoc` on the running API |

## Features
| Role | Can |
|---|---|
| **Customer** | Register or sign in with Google · browse organisations and services · join a queue · see position and wait · cancel · view ticket history |
| **Staff** | See today's queue for a service · call the next customer to a counter · start serving, complete, skip or cancel tickets |
| **Admin** | Create an organisation · add, edit and turn off services and counters · add and remove staff · see today's analytics |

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
  api/routes/        # endpoint files (auth, organisations, services, counters, members, tickets, analytics)
  models/            # SQLAlchemy models (database tables)
  schemas/           # Pydantic request/response shapes
  services/          # business logic
  create_admin.py    # create admin accounts (python -m app.create_admin)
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

## Admin accounts
Signing up (email or Google) can only create **Customer** or **Staff** accounts; the API refuses `"role": "ADMIN"`.
Admins are created from the command line instead:
```bash
ADMIN_PASSWORD='choose-a-password' python -m app.create_admin --email you@example.com --name "Your Name" --all-organisations
```
If the email already has an account, it becomes an admin and its password and name are updated.
`--all-organisations` also makes them an organisation admin of every organisation, so their Admin Dashboard opens
on one straight away. Leave out `ADMIN_PASSWORD` to be asked for the password instead.

## Data
The app only uses real data in the Supabase database; there are no demo accounts or seed scripts.
The organisations currently set up are real places in Nairobi CBD:
- **KCB Bank - Moi Avenue** (Kencom House, Moi Avenue): Cash Deposits & Withdrawals `CS`, Account Opening & Cards `AC`, Loans & Mortgages `LN`
- **I&M Bank - Kenyatta Avenue** (I&M Bank Tower, Kenyatta Avenue): Cash Services `CS`, Customer Service `CU`, Forex & Remittances `FX`
- **Huduma Centre - GPO** (Teleposta Towers, Kenyatta Avenue): National ID & Birth Certificates `ID`, Driving Licence Renewal `DL`, Business Registration `BR`

Customers and staff sign up in the app. Admins are created with `python -m app.create_admin` (see above) and
manage organisations, services, counters and staff from the Admin Dashboard.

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
| GET, POST | /api/organisations | List organisations (public) · create one (admin) |
| GET, POST, PATCH | /api/organisations/{id}/services | Services of an organisation (see below) |
| GET, POST, PATCH | /api/organisations/{id}/counters | Counters (list: org staff · create, edit, turn off: org admin) |
| GET, POST, DELETE | /api/organisations/{id}/members | Staff and admins of an organisation (org admin) |
| GET | /api/organisations/{id}/analytics | Today's ticket counts and average wait (org admin) |
| POST | /api/tickets | Customer joins a queue |
| GET | /api/tickets/me | Customer's own tickets |
| GET | /api/tickets/{id} | One ticket with live position (its customer or org staff) |
| PATCH | /api/tickets/{id}/status | Customer cancels · staff serve, complete, skip or cancel |
| GET | /api/services/{id}/queue | Today's tickets for a service (org staff) |
| POST | /api/queues/{id}/call-next | Call the longest-waiting ticket (org staff) |

## Queue rules
- **One queue per service per day.** Days follow `QUEUE_TIMEZONE` (default `Africa/Nairobi`), and ticket numbers restart daily: `GC-001`, `GC-002`, ...
- **One active ticket per customer per service** (WAITING, CALLED or SERVING). A second join gives `409 TICKET_ALREADY_ACTIVE`.
- **Status flow:** `WAITING -> CALLED -> SERVING -> COMPLETED`; staff can also skip or cancel a WAITING/CALLED ticket; customers can cancel their own WAITING/CALLED ticket. Anything else gives `409 INVALID_STATUS_CHANGE`.
- **Call next** takes the oldest WAITING ticket with `FOR UPDATE SKIP LOCKED`, so two counters never get the same customer. It returns `null` when nobody is waiting.
- **Position and estimated wait** are worked out live: position 1 is next; wait = people ahead × the service's `avg_service_minutes`.
- Every status change is stored in `ticket_events`.
- **Staff** are added by email and must already have an account (Staff or Admin role); removing them deactivates the membership.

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
| 429 | TOO_MANY_ATTEMPTS: 5 wrong passwords for the same email from the same IP block login for 15 minutes (`Retry-After` header gives the seconds). A correct password resets the count. |

**Errors on any endpoint**
| Status | Code | When |
|---|---|---|
| 503 | DATABASE_UNAVAILABLE | The database connection dropped or timed out (e.g. Supabase restarting). Try again. |
| 500 | INTERNAL_ERROR | An unexpected bug. The details are logged on the server, not sent to the browser. |

Both keep the `{"detail": {"code", "message"}}` shape and CORS headers, so the frontend shows the message
instead of "Cannot reach the server".

## Services
Endpoints for the services (queues) an organisation offers. Every service belongs to the organisation in its URL.

| Method | Path | Who | Purpose |
|---|---|---|---|
| GET | /api/organisations/{org_id}/services | Anyone | List services with `waiting_count`. Inactive ones are shown only to this organisation's admins. |
| GET | /api/organisations/{org_id}/services/{service_id} | Anyone | One service (inactive: admins only) |
| POST | /api/organisations/{org_id}/services | Org admin | Create a service |
| PATCH | /api/organisations/{org_id}/services/{service_id} | Org admin | Update details, or `{"is_active": false/true}` to deactivate/activate |

"Org admin" means a user with role `ADMIN` who created the organisation or is an active `ORG_ADMIN` in `organisation_members`.

**Create body:**
```json
{ "name": "General Consultation", "prefix": "GC", "avg_service_minutes": 10, "description": "optional" }
```
`prefix` is 1-5 letters (stored in uppercase), unique within the organisation, and used in ticket numbers (GC-001).
`avg_service_minutes` is 1-480 and defaults to 10.

**Response:**
```json
{ "id": "uuid", "organisation_id": "uuid", "name": "General Consultation", "prefix": "GC",
  "description": null, "avg_service_minutes": 10, "is_active": true, "waiting_count": 3,
  "created_at": "...", "updated_at": "..." }
```
`waiting_count` is the number of tickets with status `WAITING` for that service.

**Errors:** `ORGANISATION_NOT_FOUND`, `SERVICE_NOT_FOUND` (404) · `FORBIDDEN`, `NOT_ORGANISATION_ADMIN` (403) ·
`SERVICE_NAME_TAKEN`, `SERVICE_PREFIX_TAKEN`, `SERVICE_ALREADY_EXISTS` (409) · validation errors (422).

### Database setup & migrations
`sql/000_schema.sql` creates all seven tables (`profiles`, `organisations`, `services`, `counters`,
`organisation_members`, `tickets`, `ticket_events`) and the indexes/constraints expected by the API.
The incremental scripts that follow bring older tables up to date:

- `sql/001_auth_profiles.sql` adds `email`, `password_hash`, `google_id` and `role` to `profiles`,
  removes its dependency on Supabase's `auth.users`, and adds the case-insensitive email index.
- `sql/002_services_prefix.sql` adds `services.prefix` (1-5 uppercase letters, unique per organisation).
- `sql/003_counter_service.sql` adds `counters.service_id` (the service a counter usually serves, optional).
- `sql/004_member_counter.sql` adds `organisation_members.counter_id` (the counter a staff member usually works at, optional).

Run `000` through `004` in order in the Supabase SQL Editor. All five files are safe to run more than once.

## Tests
```bash
pytest
```
Lint before pushing: `ruff check .` (add `--fix` to fix import order and similar issues automatically).

`pytest.ini` makes every run measure coverage of `app/` (lines and branches) and **fail if it is below 80%**.
The tests use an in-memory SQLite database, so they never touch Supabase and need no `.env`.

| File | What it covers |
|---|---|
| `test_health.py` | `/health`, `/health/db` |
| `test_auth.py`, `test_google_auth.py` | Register, login, Google sign-in, `/me`, tokens |
| `test_permissions.py` | Role checks (customer, staff, admin) |
| `test_organisations.py` | Create, list and get organisations; `organisation_id` on the user |
| `test_services.py` | Create, list, edit and turn off services |
| `test_counters.py` | Create, list, edit and turn off counters |
| `test_members.py` | Add, list and remove staff |
| `test_tickets.py` | Join, cancel, history, call next, status changes, daily reset |
| `test_analytics.py` | Today's counts and average wait |

## Continuous integration
`.github/workflows/ci.yml` runs on every pull request and every push to `main`:
1. Installs Python 3.11 and `requirements.txt`
2. Runs `ruff check .` (lint and import order, rules in `ruff.toml`)
3. Runs `pytest` and fails if coverage of `app/` is below 80%
4. Checks the app starts

The tests use an in-memory SQLite database, so CI needs no secrets and never touches Supabase.

## Deployment (Vercel + Supabase)
The API runs on **Vercel** (zero-config FastAPI detection of `app/main.py` and `requirements.txt`) and the database stays on **Supabase**. When the `VERCEL` environment variable is present, `app/db/session.py` automatically switches to SQLAlchemy `NullPool`, requires SSL (`sslmode=require` unless specified), and skips startup pool warm-up so serverless functions do not hold idle connections.

1. Import this repository in Vercel (no `vercel.json` is required).
2. Add the environment variables under **Project Settings -> Environment Variables**:
   | Variable | Value |
   |---|---|
   | `DATABASE_URL` | Supabase -> **Connect** -> **Transaction pooler** (port `6543`) string. `postgres://` or `postgresql://` is accepted as-is. |
   | `JWT_SECRET` | Long random secret (`python -c "import secrets; print(secrets.token_urlsafe(48))"`). Required to start. |
   | `CORS_ORIGINS` | Exact frontend origin(s), e.g. `https://<your-frontend>.vercel.app,http://localhost:5173` (comma-separated, no trailing slashes). |
   | `CORS_ORIGIN_REGEX` | Optional regex for Vercel preview URLs, e.g. `https://queueless(-[a-z0-9-]+)*\.vercel\.app` (adjust if your frontend project slug differs). |
   | `GOOGLE_CLIENT_ID` | Optional (required for Google sign-in). Same client ID as the frontend's `VITE_GOOGLE_CLIENT_ID`. |
   | `QUEUE_TIMEZONE` | Optional, defaults to `Africa/Nairobi`. |
3. Run `sql/000_schema.sql` through `sql/004_member_counter.sql` in the Supabase SQL Editor (if not already applied), then redeploy.
4. Open `https://<your-backend>.vercel.app/health/db`. It should return `{"status": "ok", "database": "connected"}`. (Any database failure is logged to the Vercel function logs.)
5. In the frontend's Vercel project, set `VITE_API_URL=https://<your-backend>.vercel.app` (no `/api`, no trailing slash) and redeploy.
6. In Google Cloud Console (if using Google sign-in), add the frontend's Vercel URL (and `http://localhost:5173` for local dev) to the OAuth client's **Authorised JavaScript origins**.

*(A `render.yaml` blueprint is also kept in the repo if you ever deploy to Render instead; use the Session pooler port `5432` there.)*

## Contributing
Branch from `main` using `feature/`, `fix/` or `docs/` prefixes, and open a pull request.
Never commit `.env` or any credentials.
