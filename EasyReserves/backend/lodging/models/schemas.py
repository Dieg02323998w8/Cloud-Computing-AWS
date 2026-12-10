from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class AccommodationIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    rate: Any
    currency: str = Field(min_length=3, max_length=3)
    capacity: int = Field(ge=1, le=50)
    photos: list[str] = Field(default_factory=list, max_length=10)
    services: list[str] = Field(default_factory=list, max_length=30)
    published: bool = True
    description: str = Field(default="", max_length=1000)


class AccommodationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    rate: Any = None
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    capacity: int | None = Field(default=None, ge=1, le=50)
    photos: list[str] | None = Field(default=None, max_length=10)
    services: list[str] | None = Field(default=None, max_length=30)
    published: bool | None = None
    description: str | None = Field(default=None, max_length=1000)
