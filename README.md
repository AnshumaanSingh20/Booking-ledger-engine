# Booking Ledger Engine

FastAPI + Postgres seat booking. Basic stuff — health check, booking endpoint, and a reconcile route to make sure the ledger balances.

## What's in here

- `app/main.py` — FastAPI app with `/health`, `/book`, and `/admin/reconcile`
- `app/booking_service.py` — booking logic with row locking (`SELECT FOR UPDATE`) so two people can't grab the same seat
- `app/models.py` — Seat, Booking, LedgerEntry, IdempotencyKey models
- `app/schemas.py` — Pydantic schemas
- `app/database.py` — SQLAlchemy setup, reads DATABASE_URL from env
- `tests/test_ledger.py` — pytest suite (9 tests)
- `load_tests/race_condition.py` — asyncio load test for the race condition
- `load_tests/load_test.py` — bigger concurrent load test
- `docker-compose.yml` — Postgres + app services
- `Dockerfile` — builds the app image

## Running it

```bash
docker compose up --build -d
```

The app connects to Postgres via the `postgres` service name (not localhost — that's the container hostname). Set `DATABASE_URL` in `.env` if you need to override it.

Endpoints:

- `GET /health` — returns `{"status": "ok"}`
- `POST /book` — needs `Idempotency-Key` header, books a seat if it's available
- `GET /admin/reconcile` — checks that total debits equal total credits

## Load test numbers

Ran 500 requests across 50 seats (10 per seat, concurrency 50) against the container:

- 50 successful bookings (200), 450 conflicts (409), 0 errors
- Avg latency ~177ms, p95 ~254ms
- Reconcile shows debits = credits (1500.00), no balance drift

Only one booking per seat even when 10 people hit it at once — the row lock handles that.

## Tests

```bash
pytest tests/test_ledger.py -v
```

Covers concurrent booking on the last seat, idempotency keys, invalid seat rollback, and reconciliation.
