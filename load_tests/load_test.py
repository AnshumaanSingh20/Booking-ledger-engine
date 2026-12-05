import asyncio
import time
import json
import statistics
import httpx
from decimal import Decimal

BASE_URL = "http://localhost:8000"
NUM_SEATS = 50
REQUESTS_PER_SEAT = 10
TOTAL_REQUESTS = NUM_SEATS * REQUESTS_PER_SEAT
CONCURRENCY = 50


def seed_seats_via_sql():
    """Seed seats directly via Docker exec psql since we can't run SQL from here easily.
    This is a placeholder - seats are seeded via the HTTP API's idempotency or via psql."""
    pass


async def book_attempt(client, seat_number, user_id, amount, idem_key, retries=3):
    """Attempt to book a seat with retry on 409 conflict."""
    last_status = None
    last_body = None
    for attempt in range(retries):
        start = time.perf_counter()
        try:
            resp = await client.post(
                f"{BASE_URL}/book",
                json={
                    "seat_number": seat_number,
                    "user_id": user_id,
                    "amount": str(amount),
                },
                headers={"Idempotency-Key": idem_key},
            )
            latency_ms = (time.perf_counter() - start) * 1000
            return resp.status_code, latency_ms, resp.json() if resp.status_code == 200 else None
        except httpx.HTTPStatusError as e:
            latency_ms = (time.perf_counter() - start) * 1000
            last_status = e.response.status_code
            last_body = e.response.json() if e.response.status_code == 200 else None
            if e.response.status_code == 409:
                return 409, latency_ms, None
            await asyncio.sleep(0.05 * (attempt + 1))
        except Exception as e:
            latency_ms = (time.perf_counter() - start) * 1000
            await asyncio.sleep(0.1 * (attempt + 1))
    return last_status or 500, latency_ms, last_body


async def main():
    # Seed seats via psql through docker exec is done externally; here we just load test
    # Create semaphore for concurrency limiting
    semaphore = asyncio.Semaphore(CONCURRENCY)

    async def limited_book(client, seat_idx, req_idx):
        async with semaphore:
            seat_number = f"SEAT-{seat_idx:03d}"
            user_id = f"user-{seat_idx}-{req_idx}"
            amount = 25.00 + (seat_idx % 10)
            idem_key = f"load-{seat_idx}-{req_idx}"
            return await book_attempt(client, seat_number, user_id, amount, idem_key)

    async with httpx.AsyncClient(timeout=httpx.Timeout(30.0)) as client:
        tasks = []
        for seat_idx in range(NUM_SEATS):
            for req_idx in range(REQUESTS_PER_SEAT):
                tasks.append(limited_book(client, seat_idx, req_idx))

        start_all = time.perf_counter()
        results = await asyncio.gather(*tasks, return_exceptions=True)
        total_elapsed = time.perf_counter() - start_all

    # Process results
    statuses = []
    latencies = []
    successes = 0
    conflicts = 0
    others = 0

    for r in results:
        if isinstance(r, Exception):
            others += 1
            statuses.append("EXCEPTION")
            latencies.append(0)
            continue
        status_code, latency_ms, _ = r
        statuses.append(status_code)
        latencies.append(latency_ms)
        if status_code == 200:
            successes += 1
        elif status_code == 409:
            conflicts += 1
        else:
            others += 1

    latencies_sorted = sorted([l for l in latencies if l > 0])
    avg_latency = statistics.mean(latencies_sorted) if latencies_sorted else 0
    p95_latency = statistics.quantiles(latencies_sorted, n=100)[94] if len(latencies_sorted) >= 20 else 0

    print("=" * 60)
    print("LOAD TEST RESULTS")
    print("=" * 60)
    print(f"Total requests:    {TOTAL_REQUESTS}")
    print(f"Successful (200):  {successes}")
    print(f"Conflicts (409):   {conflicts}")
    print(f"Other/errors:      {others}")
    print(f"Concurrency:       {CONCURRENCY}")
    print(f"Seats:             {NUM_SEATS}")
    print(f"Requests/seat:     {REQUESTS_PER_SEAT}")
    print(f"Total elapsed:     {total_elapsed:.2f}s")
    print(f"Throughput:        {TOTAL_REQUESTS / total_elapsed:.1f} req/s")
    print("-" * 60)
    print(f"Average latency:   {avg_latency:.2f} ms")
    print(f"p95 latency:       {p95_latency:.2f} ms")
    print("=" * 60)

    # Check reconciliation
    try:
        resp = httpx.get(f"{BASE_URL}/admin/reconcile", timeout=10.0)
        reconcile = resp.json()
        print("-" * 60)
        print("RECONCILIATION:")
        print(json.dumps(reconcile, indent=2))
    except Exception as e:
        print(f"Reconcile check failed: {e}")

    return {
        "total_requests": TOTAL_REQUESTS,
        "successes": successes,
        "conflicts": conflicts,
        "others": others,
        "avg_latency_ms": round(avg_latency, 2),
        "p95_latency_ms": round(p95_latency, 2),
        "total_elapsed_s": round(total_elapsed, 2),
        "throughput_rps": round(TOTAL_REQUESTS / total_elapsed, 1),
    }


if __name__ == "__main__":
    asyncio.run(main())
