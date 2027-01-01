# Nobat — سیستم نوبت‌دهی

Nobat یک سامانه عمومی نوبت‌دهی است: ارائه‌دهنده‌ها و خدمت‌ها تعریف می‌شوند،
ساعت کاری هفتگی هر ارائه‌دهنده مشخص می‌شود و مشتری‌ها می‌توانند از صفحه فارسی
و راست‌چین سامانه، در بازه‌های آزاد نوبت رزرو کنند؛ بدون تداخل زمانی برای
یک ارائه‌دهنده. لغو و جابه‌جایی نیز از طریق API در دسترس است.

A general-purpose appointment booking API and Persian RTL frontend built with
FastAPI, SQLModel and PostgreSQL (SQLite for local development/tests). The
frontend is dependency-free vanilla HTML/CSS/JavaScript and is served by the
same FastAPI process, so one deployment exposes both the page and the API.

## Features (v1)

- Providers with per-provider timezone (default `Asia/Tehran`)
- Global services with duration and optional price
- Weekly working hours per provider
- Availability lookup for a provider + service + date
- Booking with overlap prevention and working-hours validation
- Cancel / reschedule (admin API key, or the customer's phone number)
- Appointment statuses: `booked`, `cancelled`, `completed`, `no_show`
- Persian RTL booking frontend at `/` (service/provider, next 14 Jalali
  days, free slots, booking summary and confirmation)
- Simple admin UI for first-time setup and appointment status management;
  the admin key is kept only in `sessionStorage`
- Admin endpoints protected by an `X-API-Key` header
- Alembic migrations, Docker Compose for development and production

Not in v1: SMS/notifications, online payments, customer accounts.

## Quick start (local)

```bash
uv sync
export ADMIN_API_KEY="$(openssl rand -hex 32)"   # required for admin endpoints
uv run fastapi dev src/nobat/main.py
```

Without `DATABASE_URL` the app uses a local SQLite file (`nobat.db`) and
creates tables on startup. Open the booking page at
<http://127.0.0.1:8000/> and interactive API docs at
<http://127.0.0.1:8000/docs>. On a fresh database, open the admin section
from the page header, enter `ADMIN_API_KEY`, then create a provider, a
service, and working hours before taking bookings.

Try it:

```bash
# Create a provider and a service (admin)
curl -X POST localhost:8000/providers -H "X-API-Key: $ADMIN_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"name": "Dr. Example", "timezone": "Asia/Tehran"}'
curl -X POST localhost:8000/services -H "X-API-Key: $ADMIN_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"name": "Consultation", "duration_minutes": 30}'

# Working hours: Mondays (weekday=0) 09:00-12:00 local time
curl -X POST localhost:8000/providers/1/working-hours \
  -H "X-API-Key: $ADMIN_API_KEY" -H 'Content-Type: application/json' \
  -d '{"weekday": 0, "start_time": "09:00", "end_time": "12:00"}'

# Availability and booking (public)
curl 'localhost:8000/availability?provider_id=1&service_id=1&date=2027-01-04'
curl -X POST localhost:8000/appointments -H 'Content-Type: application/json' -d '{
  "provider_id": 1, "service_id": 1,
  "starts_at": "2027-01-04T09:00:00+03:30",
  "customer": {"full_name": "Test Customer", "phone": "+989120000000"}
}'
```

## API overview

Public:

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health`, `/ping` | Liveness |
| GET | `/providers`, `/providers/{id}` | Active providers |
| GET | `/services`, `/services/{id}` | Active services |
| GET | `/providers/{id}/working-hours` | Weekly working blocks |
| GET | `/availability?provider_id=&service_id=&date=` | Free slots |
| POST | `/appointments` | Book an appointment |
| POST | `/appointments/{id}/cancel` | Cancel (customer phone or admin key) |
| POST | `/appointments/{id}/reschedule` | Reschedule (customer phone or admin key) |

Admin (`X-API-Key: $ADMIN_API_KEY`): create/update/deactivate providers and
services, manage working hours, list/get appointments and customers, and
`PATCH /appointments/{id}/status` for `completed` / `no_show` / `cancelled`.

Notes:

- List endpoints (`/providers`, `/services`, `/customers`,
  `/appointments`) accept bounded pagination: `limit` defaults to 50 and
  must be 1-100, and `offset` defaults to 0 and must be non-negative.
- `starts_at` must be timezone-aware. Responses include UTC times plus
  provider-local times.
- Inactive providers/services are hidden from public list *and* detail
  endpoints (HTTP 404); admins can still fetch them with the API key and
  reactivate them via `PATCH ... {"is_active": true}`.
- Public booking/cancel/reschedule responses contain no `customer`
  object: knowing a phone number must not reveal the stored name/email
  for it, and public booking never overwrites an existing customer's
  stored profile. Responses to requests carrying a valid admin key keep
  the full shape including `customer`.
- If `ADMIN_API_KEY` is not set, admin endpoints fail closed with HTTP 503.
- Overlapping a booked appointment returns HTTP 409; booking in the past or
  outside working hours returns HTTP 422.

## Frontend

The frontend needs no Node.js build step and calls the API on the same
origin with relative paths:

- `/` — Persian RTL booking flow and admin section
- `/static/css/*.css` — base, booking, and admin styles
- `/static/js/*.js` — small ES modules for the API client, formatting,
  booking flow, admin tools, and view switching

The admin key is never embedded in code or written to `localStorage`; after
the admin enters it, the page keeps it only in `sessionStorage` for that
browser session. Because FastAPI serves both the page and API, the existing
Docker and single-service Vercel deployments do not need a separate frontend
service or CORS configuration.

## Development

```bash
uv run pytest              # tests
uv run ruff check .        # lint
uv run ruff format .       # format
```

Project layout:

```text
src/nobat/
  main.py          # app factory, health endpoints, error handler
  config.py        # settings from environment variables
  database.py      # engine/session
  errors.py        # domain errors (mapped to HTTP in main.py)
  models.py        # registry importing every domain model
  auth/            # admin API-key dependencies
  catalog/         # providers, services, working hours
  customers/       # customers created through booking
  appointments/    # availability, booking rules, appointment lifecycle
  common/          # shared models, schemas, pagination, persistence helpers
  web/             # frontend router + static HTML/CSS/JS
  migrations/      # Alembic migrations (Alembic, not FastAPI, owns these)
tests/             # API and config tests

Each domain package keeps its own `models.py`, `schemas.py`, `repository.py`
(database queries/writes only), `service.py` (business rules and transaction
boundaries), and thin `router.py`, so a feature can be read and changed in
one place. Dependencies flow one way: router -> service -> repository ->
models. Request schemas reject unknown fields (`extra="forbid"`).
```

## Production

### Required secrets / environment

Production Compose refuses to start unless these are set. Provide them as
GitHub Secrets (for the deploy workflow) and/or in the server environment
— never commit real values. See `.env.example` for placeholders.

| Variable | Used by |
| --- | --- |
| `POSTGRES_USER` | `db` service (initializes the database/user) |
| `POSTGRES_PASSWORD` | `db` service |
| `POSTGRES_DB` | `db` service |
| `DATABASE_URL` | `app` service and Alembic, e.g. `postgresql+psycopg://USER:PASSWORD@db:5432/nobat` (host `db` resolves only inside the Compose network) |
| `ADMIN_API_KEY` | `app` service (admin endpoints; generate with `openssl rand -hex 32`) |
| `ENVIRONMENT` | `production` hides `/docs` and `/openapi.json` unless `ENABLE_DOCS=true` |

The deploy workflow must export all five (from GitHub Secrets) before
running Compose; `IMAGE_TAG` is set by the workflow itself.

### Deploy with Docker Compose (production)

The production database publishes no host port and automatic table
creation is disabled (`AUTO_CREATE_TABLES=false`), so migrations must run
inside the Compose network, through the `app` service:

```bash
export POSTGRES_USER=... POSTGRES_PASSWORD=... POSTGRES_DB=nobat
export DATABASE_URL=postgresql+psycopg://USER:PASSWORD@db:5432/nobat
export ADMIN_API_KEY="$(openssl rand -hex 32)"

docker compose -f docker-compose.prod.yml pull app
docker compose -f docker-compose.prod.yml up -d db
# Wait for the db healthcheck, then migrate inside the network:
docker compose -f docker-compose.prod.yml run --rm app \
  uv run --no-sync alembic upgrade head
docker compose -f docker-compose.prod.yml up -d --remove-orphans
```

Without Compose, run `uv run alembic upgrade head` against a reachable
`DATABASE_URL` first, then
`AUTO_CREATE_TABLES=false uv run fastapi run src/nobat/main.py --port 80`.

> ⚠️ An earlier version of the deploy workflow contained a plaintext
> database URL in this public repository. Rotate that database password and
> keep the replacement only in GitHub Secrets / the server environment.

### Upgrading an existing local Compose volume

PostgreSQL only applies `POSTGRES_USER` / `POSTGRES_PASSWORD` /
`POSTGRES_DB` when initializing an *empty* data directory. If you ran an
older version of `docker-compose.yml`, your existing `pgdata` volume keeps
its original credentials, and the new defaults will not match it. Either:

- set `POSTGRES_USER`, `POSTGRES_PASSWORD` and `POSTGRES_DB` in `.env` to
  the credentials the volume was created with (keeps local data; note the
  old committed development password must not be reused anywhere real), or
- recreate the volume with `docker compose down -v` and start fresh —
  this **deletes the local database**.
