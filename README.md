# Nobat — سیستم نوبت‌دهی

Nobat یک API عمومی نوبت‌دهی است: ارائه‌دهنده‌ها و خدمت‌ها تعریف می‌شوند،
ساعت کاری هفتگی هر ارائه‌دهنده مشخص می‌شود و مشتری‌ها می‌توانند در بازه‌های
آزاد نوبت رزرو، لغو یا جابه‌جا کنند؛ بدون تداخل زمانی برای یک ارائه‌دهنده.

A general-purpose appointment booking API built with FastAPI, SQLModel and
PostgreSQL (SQLite for local development/tests).

## Features (v1)

- Providers with per-provider timezone (default `Asia/Tehran`)
- Global services with duration and optional price
- Weekly working hours per provider
- Availability lookup for a provider + service + date
- Booking with overlap prevention and working-hours validation
- Cancel / reschedule (admin API key, or the customer's phone number)
- Appointment statuses: `booked`, `cancelled`, `completed`, `no_show`
- Admin endpoints protected by an `X-API-Key` header
- Alembic migrations, Docker Compose for development and production

Not in v1: frontend, SMS/notifications, online payments, customer accounts.

## Quick start (local)

```bash
uv sync
export ADMIN_API_KEY="$(openssl rand -hex 32)"   # required for admin endpoints
uv run fastapi dev app/main.py
```

Without `DATABASE_URL` the app uses a local SQLite file (`nobat.db`) and
creates tables on startup. Interactive docs: <http://127.0.0.1:8000/docs>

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

- `starts_at` must be timezone-aware. Responses include UTC times plus
  provider-local times.
- If `ADMIN_API_KEY` is not set, admin endpoints fail closed with HTTP 503.
- Overlapping a booked appointment returns HTTP 409; booking in the past or
  outside working hours returns HTTP 422.

## Development

```bash
uv run pytest              # tests
uv run ruff check .        # lint
uv run ruff format .       # format
```

Project layout:

```text
app/
  main.py        # app factory, health endpoints, error handler
  config.py      # settings from environment variables
  database.py    # engine/session
  security.py    # admin API-key auth
  errors.py      # domain errors (mapped to HTTP in main.py)
  models/        # SQLModel tables, one module per entity
  schemas/       # request/response schemas by domain
  services/      # business logic (catalog, appointments, booking rules)
  routes/        # thin FastAPI routers
migrations/      # Alembic migrations
tests/           # API and config tests
```

## Production

1. Set `DATABASE_URL` (PostgreSQL), a strong `ADMIN_API_KEY`, and
   `AUTO_CREATE_TABLES=false` in the environment / GitHub Secrets.
   See `.env.example` — never commit real secrets.
2. Run migrations: `uv run alembic upgrade head`
3. Run the app: `uv run fastapi run app/main.py --port 80`
   or use `docker-compose.prod.yml` with `POSTGRES_USER`,
   `POSTGRES_PASSWORD`, `POSTGRES_DB`, `DATABASE_URL` and `ADMIN_API_KEY`
   provided through the environment.

> ⚠️ An earlier version of the deploy workflow contained a plaintext
> database URL in this public repository. Rotate that database password and
> keep the replacement only in GitHub Secrets / the server environment.
