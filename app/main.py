from fastapi import FastAPI, Depends, Header, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func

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
