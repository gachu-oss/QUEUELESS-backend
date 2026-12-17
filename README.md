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
  seed_demo.py       # demo accounts and data (python -m app.seed_demo)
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

## Demo accounts and data
Fill the database with demo accounts and a live-looking queue:
```bash
python -m app.seed_demo
```
It only adds what is missing, so it is safe to run again. It also removes the "QueueLess Demo" clinic and bank
made by earlier versions of the script, with their tickets. Queues restart every day, so **run it on the morning
of a demo**: it adds a fresh queue for today if today has none yet.

All demo accounts use the password **`QueueLess2026`** (set `DEMO_PASSWORD` before seeding to change it).

| Role | Email | Name | What you see after logging in |
|---|---|---|---|
| Admin | `admin@queueless.demo` | Amina Wanjiru | Admin Dashboard of KCB Bank - Moi Avenue: services, counters, staff and today's analytics |
| Staff | `staff1@queueless.demo` | Brian Otieno | Staff Dashboard, KCB Teller 1 (Cash Deposits & Withdrawals) |
| Staff | `staff2@queueless.demo` | Cynthia Mutua | Staff Dashboard, KCB Customer Service Desk (Account Opening & Cards) |
| Customer | `customer1@queueless.demo` … `customer5@queueless.demo` | David, Esther, Faith, George, Halima | Their ticket and history |

**Demo data**
Real places in Nairobi CBD:
- **KCB Bank - Moi Avenue** (Kencom House, Moi Avenue): Cash Deposits & Withdrawals `CS` (5 min), Account Opening & Cards `AC` (12 min), Loans & Mortgages `LN` (15 min); Teller 1, Customer Service Desk, Loans Desk
- **I&M Bank - Kenyatta Avenue** (I&M Bank Tower, Kenyatta Avenue): Cash Services `CS` (4 min), Customer Service `CU` (10 min), Forex & Remittances `FX` (8 min); Teller 1, Desk 1, Forex Desk
- **Huduma Centre - GPO** (Teleposta Towers, Kenyatta Avenue): National ID & Birth Certificates `ID` (15 min), Driving Licence Renewal `DL` (10 min), Business Registration `BR` (12 min); Counters 1-3
- **Today's KCB cash queue:** `CS-001` and `CS-002` completed, `CS-003` being served, `CS-004` and `CS-005` waiting.
  The Admin's analytics shows real counts and an average wait.

**Suggested demo flow**
1. Log in as `customer5@queueless.demo`: KCB ticket `CS-005`, position 2, about 5 minutes wait.
2. Log in as `staff1@queueless.demo`: open Cash Deposits & Withdrawals, complete `CS-003`, press **Call next**: `CS-004` is called.
3. Back as the customer: now position 1.
4. Log in as `admin@queueless.demo`: analytics updates; add a service or a counter; add a staff member.
5. Register a new customer and join Huduma Centre's Driving Licence Renewal queue: they get `DL-001`.

The demo emails use the made-up `queueless.demo` domain, so no real mailbox is involved.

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

### Database change
`sql/001_auth_profiles.sql` adds `email`, `password_hash`, `google_id` and `role` to `profiles`
and removes its dependency on Supabase's `auth.users`. It has already been applied to the shared Supabase project.

`sql/002_services_prefix.sql` adds `services.prefix` (1-5 uppercase letters, unique per organisation).

`sql/003_counter_service.sql` adds `counters.service_id` (the service a counter usually serves, optional).

`sql/004_member_counter.sql` adds `organisation_members.counter_id` (the counter a staff member usually works at, optional).

Run 003 and 004 once in the Supabase SQL editor before using counters and staff members. Both are safe to run more than once.

## Tests
```bash
pytest
```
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
2. Runs `pytest` and fails if coverage of `app/` is below 80%
3. Checks the app starts

The tests use an in-memory SQLite database, so CI needs no secrets and never touches Supabase.

## Deployment (Render + Supabase)
The API runs on Render and the database stays on Supabase. `render.yaml` describes the service.

1. Render dashboard -> **New -> Blueprint** -> choose this repository. Render reads `render.yaml`.
2. Fill in the secret values it asks for:
   | Variable | Value |
   |---|---|
   | `DATABASE_URL` | Supabase -> **Connect** -> **Session pooler** string. `postgres://` or `postgresql://` is accepted as-is. |
   | `GOOGLE_CLIENT_ID` | Same client ID as the frontend's `VITE_GOOGLE_CLIENT_ID` |
   | `CORS_ORIGINS` | The frontend's Vercel URL, e.g. `https://queueless.vercel.app` (comma-separate several) |

   `JWT_SECRET` is generated by Render. `CORS_ORIGIN_REGEX` already allows Vercel preview URLs.
3. Deploy. Render installs the requirements, starts `uvicorn` and checks `GET /health`.
4. Open `https://<your-service>.onrender.com/health/db`. It should return `{"status": "ok", ...}`.
5. In the frontend's Vercel project, set `VITE_API_URL=https://<your-service>.onrender.com` (no `/api`, no trailing slash) and redeploy.
6. In Google Cloud Console, add the Vercel URL to the OAuth client's **Authorised JavaScript origins**.

Every merge to `main` redeploys automatically. On the free plan the service sleeps when idle,
so the first request after a while takes about a minute.

## Contributing
Branch from `main` using `feature/`, `fix/` or `docs/` prefixes, and open a pull request.
Never commit `.env` or any credentials.
