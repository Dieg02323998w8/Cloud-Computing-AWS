from __future__ import annotations

from pydantic import BaseModel, Field


class LodgingIn(BaseModel):
    accommodation_id: str
    nights: int = Field(default=1, ge=1, le=60)
    units: int = Field(default=1, ge=1, le=100)


class TransportIn(BaseModel):
    vehicle_id: str


class BookingIn(BaseModel):
    event_id: str
    quantity: int
    kind: str = "INDIVIDUAL"
    promo_code: str | None = Field(default=None, max_length=40)
    document_type: str | None = None
    document_number: str | None = None
    waitlist: bool = False


class IntegralIn(BaseModel):
    event_id: str
    quantity: int
    kind: str = "INDIVIDUAL"
    promo_code: str | None = Field(default=None, max_length=40)
    document_type: str | None = None
    document_number: str | None = None
    lodging: LodgingIn | None = None
    transport: TransportIn | None = None


class QuoteIn(BaseModel):
    event_id: str
    quantity: int
    kind: str = "INDIVIDUAL"
    promo_code: str | None = Field(default=None, max_length=40)
    lodging: LodgingIn | None = None
    transport: TransportIn | None = None


class PromoValidateIn(BaseModel):
    event_id: str
    code: str = Field(max_length=40)
    quantity: int | None = None
    kind: str = "INDIVIDUAL"


class FavoriteIn(BaseModel):
    event_id: str
