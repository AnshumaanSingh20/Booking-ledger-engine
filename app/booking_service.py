from fastapi import HTTPException
from sqlalchemy.orm import Session

from app import models, schemas


def book_seat(db: Session, booking_in: schemas.BookingRequest):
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

    ledger_entry = models.LedgerEntry(
        booking_id=booking.id,
        type="debit",
        amount=booking_in.amount,
        reference=f"booking:{booking.id}",
    )
    db.add(ledger_entry)

    seat.status = "booked"
    db.commit()
    db.refresh(booking)

    return schemas.BookingResponse(
        booking_id=booking.id,
        seat_number=seat.seat_number,
        user_id=booking.user_id,
        status=booking.status,
        amount=booking.amount,
    )
