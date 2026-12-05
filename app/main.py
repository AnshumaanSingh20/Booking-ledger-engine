from fastapi import FastAPI, Depends, Header, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import func
import os

from app import schemas
from app.booking_service import book_seat
from app.database import engine, get_db
from app import models

models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="Booking Ledger Engine")


@app.get("/health", response_model=schemas.HealthResponse)
def health():
    return {"status": "ok"}


@app.post("/book", response_model=schemas.BookingResponse)
def book(
    booking_in: schemas.BookingRequest,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    db: Session = Depends(get_db),
):
    return book_seat(db, booking_in, idempotency_key)


@app.get("/admin/reconcile", response_model=schemas.ReconcileResponse)
def reconcile(db: Session = Depends(get_db)):
    total_debit = (
        db.query(func.coalesce(func.sum(models.LedgerEntry.amount), 0))
        .filter(models.LedgerEntry.type == "debit")
        .scalar()
    )
    total_credit = (
        db.query(func.coalesce(func.sum(models.LedgerEntry.amount), 0))
        .filter(models.LedgerEntry.type == "credit")
        .scalar()
    )
    matched = total_debit == total_credit
    return schemas.ReconcileResponse(
        matched=matched,
        total_debit=total_debit,
        total_credit=total_credit,
        detail="Balanced" if matched else "MISMATCH",
    )


@app.get("/bookings")
def list_bookings(db: Session = Depends(get_db)):
    seats = db.query(models.Seat).order_by(models.Seat.seat_number).all()
    bookings = (
        db.query(models.Booking)
        .order_by(models.Booking.created_at.desc())
        .limit(20)
        .all()
    )
    total = len(seats)
    available = sum(1 for s in seats if s.status == "available")
    booked = sum(1 for s in seats if s.status == "booked")
    return {
        "seats": [
            {
                "seat_number": s.seat_number,
                "status": s.status,
                "id": s.id,
            }
            for s in seats
        ],
        "bookings": [
            {
                "seat_number": b.seat.seat_number if b.seat else "Unknown",
                "user_id": b.user_id,
                "amount": str(b.amount),
                "status": b.status,
                "created_at": b.created_at.isoformat() if b.created_at else None,
            }
            for b in bookings
        ],
        "total": total,
        "available": available,
        "booked": booked,
        "bookings_count": len(bookings),
    }


# Serve frontend
FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "frontend", "static")
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


@app.get("/", response_class=FileResponse)
def frontend():
    return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))
