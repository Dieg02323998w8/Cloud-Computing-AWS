from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class VehicleIn(BaseModel):
    type: str = Field(min_length=2, max_length=60)
    capacity: int = Field(ge=1, le=100)
    rate: Any
    currency: str = Field(min_length=3, max_length=3)
    available: bool = True


class VehicleUpdate(BaseModel):
    type: str | None = Field(default=None, min_length=2, max_length=60)
    capacity: int | None = Field(default=None, ge=1, le=100)
    rate: Any = None
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    available: bool | None = None


class DriverIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    license: str = Field(min_length=3, max_length=30)
    vehicle_id: str | None = None
    active: bool = True


class DriverUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    license: str | None = Field(default=None, min_length=3, max_length=30)
    vehicle_id: str | None = None
    active: bool | None = None
