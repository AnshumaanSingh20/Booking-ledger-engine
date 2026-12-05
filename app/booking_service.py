import json
from fastapi import HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app import models, schemas


def book_seat(db: Session, booking_in: schemas.BookingRequest, idempotency_key: str = None):
    # Idempotency: if this key was already processed, return the stored response
    # immediately without re-charging or re-booking.
    if idempotency_key:
        existing = (
            db.query(models.IdempotencyKey)
            .filter(models.IdempotencyKey.key == idempotency_key)
            .first()
        )
        if existing:
            return JSONResponse(
                status_code=existing.status_code or 200,
                content=json.loads(existing.response_body) if existing.response_body else {},
            )

    # Pessimistic row lock: lock the seat row before checking availability.
    seat = (
        db.query(models.Seat)
        .filter(models.Seat.seat_number == booking_in.seat_number)
        .with_for_update()
        .first()
    )
    if not seat:
        raise HTTPException(status_code=404, detail="Seat not found")
    if seat.status != "available":
        raise HTTPException(status_code=409, detail="Seat already booked")

    booking = models.Booking(
        seat_id=seat.id,
        user_id=booking_in.user_id,
        status="confirmed",
        amount=booking_in.amount,
    )
    db.add(booking)
    db.flush()

    # Double-entry ledger: balanced debit and credit within the same transaction.
    debit_entry = models.LedgerEntry(
        booking_id=booking.id,
        type="debit",
        amount=booking_in.amount,
        reference=f"booking:{booking.id}:user:{booking_in.user_id}",
    )
    credit_entry = models.LedgerEntry(
        booking_id=booking.id,
        type="credit",
        amount=booking_in.amount,
        reference=f"booking:{booking.id}:venue",
    )
    db.add(debit_entry)
    db.add(credit_entry)

    seat.status = "booked"

    # Persist idempotency key in the same transaction so it commits atomically
    # with the booking and ledger entries.
    if idempotency_key:
        response_body = {
            "booking_id": booking.id,
            "seat_number": seat.seat_number,
            "user_id": booking.user_id,
            "status": booking.status,
            "amount": str(booking.amount),
        }
        idem_key = models.IdempotencyKey(
            key=idempotency_key,
            request_id=f"{booking_in.user_id}:{booking_in.seat_number}",
            response_body=json.dumps(response_body),
            status_code=200,
        )
        db.add(idem_key)

    db.commit()
    db.refresh(booking)

    return schemas.BookingResponse(
        booking_id=booking.id,
        seat_number=seat.seat_number,
        user_id=booking.user_id,
        status=booking.status,
        amount=booking.amount,
    )
