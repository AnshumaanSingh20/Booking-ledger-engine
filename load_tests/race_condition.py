import asyncio
import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import DATABASE_URL
from app import models

BASE_URL = "http://127.0.0.1:8000"
SEAT_NUMBER = "A1"
CONCURRENT_REQUESTS = 100
BOOKING_AMOUNT = 25.00


def seed_seat():
    engine = create_engine(DATABASE_URL)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    try:
        seat = db.query(models.Seat).filter(models.Seat.seat_number == SEAT_NUMBER).first()
        if not seat:
            seat = models.Seat(seat_number=SEAT_NUMBER, status="available")
            db.add(seat)
        else:
            seat.status = "available"
        db.commit()
        db.refresh(seat)
    finally:
        db.close()


async def book_seat(client, index):
    response = await client.post(
        f"{BASE_URL}/book",
        json={
            "seat_number": SEAT_NUMBER,
            "user_id": f"user-{index}",
            "amount": BOOKING_AMOUNT,
        },
        headers={"Idempotency-Key": f"race-{index}"},
    )
    return response.status_code, response.json() if response.status_code == 200 else None


async def main():
    seed_seat()

    async with httpx.AsyncClient() as client:
        tasks = [book_seat(client, i) for i in range(CONCURRENT_REQUESTS)]
        results = await asyncio.gather(*tasks)

    successes = [r for r in results if r[0] == 200]
    conflicts = [r for r in results if r[0] == 409]
    others = [r for r in results if r[0] not in (200, 409)]

    print(f"Total requests:    {CONCURRENT_REQUESTS}")
    print(f"Successful (200):  {len(successes)}")
    print(f"Conflicts (409):   {len(conflicts)}")
    print(f"Other:             {len(others)}")

    if len(successes) > 1:
        print("RACE CONDITION DETECTED: multiple bookings succeeded for the same seat.")
    elif len(successes) == 1:
        print("Only one booking succeeded (row locking or serialization worked).")
    else:
        print("No bookings succeeded.")


if __name__ == "__main__":
    asyncio.run(main())
