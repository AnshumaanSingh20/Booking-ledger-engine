from pydantic import BaseModel, Field
from decimal import Decimal
from datetime import datetime
from typing import Optional


class SeatBase(BaseModel):
    seat_number: str
    status: str = "available"


class SeatCreate(SeatBase):
    pass


class SeatRead(SeatBase):
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class BookingBase(BaseModel):
    seat_id: int
    user_id: str
    amount: Decimal = Field(gt=0)


class BookingCreate(BookingBase):
    pass


class BookingRead(BookingBase):
    id: int
    status: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class BookingRequest(BaseModel):
    seat_number: str
    user_id: str
    amount: Decimal = Field(gt=0)


class BookingResponse(BaseModel):
    booking_id: int
    seat_number: str
    user_id: str
    status: str
    amount: Decimal


class LedgerEntryBase(BaseModel):
    booking_id: int
    type: str
    amount: Decimal
    reference: Optional[str] = None


class LedgerEntryCreate(LedgerEntryBase):
    pass


class LedgerEntryRead(LedgerEntryBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


class IdempotencyKeyBase(BaseModel):
    key: str
    request_id: str
    response_body: Optional[str] = None
    status_code: Optional[int] = None


class IdempotencyKeyRead(IdempotencyKeyBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


class HealthResponse(BaseModel):
    status: str


class ReconcileResponse(BaseModel):
    matched: bool
    total_debit: Decimal
    total_credit: Decimal
    detail: str
