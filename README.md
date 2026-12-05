# Booking Ledger Engine

A FastAPI + PostgreSQL seat-booking system with pessimistic row locking, idempotency keys, double-entry ledger, and reconciliation.

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check |
| POST | `/book` | Book a seat (requires `Idempotency-Key` header) |
| GET | `/admin/reconcile` | Verify total debits equal total credits |

## Run with Docker

```bash
docker compose up --build -d
```

The app service connects to PostgreSQL via the `postgres` service hostname (configured in `.env` via `DATABASE_URL`).

## Load Test Results

500 concurrent requests across 50 seats (10 requests per seat, concurrency 50), run against the containerized API:

| Metric | Value |
|--------|-------|
| Total requests | 500 |
| Successful bookings (200) | 50 |
| Rejected conflicts (409) | 450 |
| Errors | 0 |
| Average latency | 176.91 ms |
| p95 latency | 254.39 ms |
| Throughput | 260.9 req/s |
| Reconciliation | matched: true, debits = credits = 1500.00 |

**Zero balance drift** — every successful booking writes a balanced debit + credit ledger entry in the same transaction. Reconciliation confirms total debits equal total credits.

**No double-booking** — exactly one successful booking per seat even under 10x concurrent contention, enforced by `SELECT ... FOR UPDATE` row locking.

## Resume Bullets

- Built a FastAPI + PostgreSQL seat-booking engine with pessimistic row locking (`SELECT FOR UPDATE`) that eliminated double-booking under concurrent load: 500 requests across 50 seats produced exactly 50 successful bookings and 450 clean 409 conflicts.
- Implemented idempotency keys and double-entry ledger (balanced debit/credit) with atomic transactions; reconciliation confirmed zero balance drift (debits = credits = 1500.00).
- Achieved p95 latency of 254 ms and throughput of 261 req/s under concurrent containerized load.
- Containerized with Docker (Python 3.13-slim, Uvicorn on port 8000) and orchestrated with docker-compose (PostgreSQL + app services).

## Testing

```bash
pytest tests/test_ledger.py -v
```

9 tests passing covering concurrency, idempotency, rollback, and reconciliation.
