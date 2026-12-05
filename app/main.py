from fastapi import FastAPI, Depends, Header
from sqlalchemy.orm import Session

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
    idempotency_key: str = Header(None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
):
    return book_seat(db, booking_in)
