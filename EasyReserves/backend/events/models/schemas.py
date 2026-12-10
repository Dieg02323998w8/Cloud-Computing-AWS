from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class EventIn(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    category: str = Field(min_length=2, max_length=40)
    date: str
    country: str = Field(min_length=2, max_length=60)
    region: str | None = Field(default=None, max_length=80)
    city: str = Field(min_length=2, max_length=80)
    zone: str = Field(min_length=1, max_length=80)
    location: str = Field(default="", max_length=160)
    price: Any
    currency: str = Field(min_length=3, max_length=3)
    capacity: Any
    description: str = Field(default="", max_length=2000)
    discounts: dict[str, Any] | None = None
    image_key: str | None = Field(default=None, max_length=200)


class EventUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=120)
    category: str | None = Field(default=None, min_length=2, max_length=40)
    date: str | None = None
    location: str | None = Field(default=None, max_length=160)
    price: Any = None
    capacity: Any = None
    description: str | None = Field(default=None, max_length=2000)
    discounts: dict[str, Any] | None = None
    image_key: str | None = Field(default=None, max_length=200)


class PromoIn(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    percent: Any = None
    free: bool = False


class LinkIn(BaseModel):
    provider_id: str = Field(min_length=1)
