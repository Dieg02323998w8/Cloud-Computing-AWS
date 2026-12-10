from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class AccountIn(BaseModel):
    role: str
    name: str = Field(min_length=2, max_length=120)
    country: str = Field(min_length=2, max_length=60)
    region: str | None = Field(default=None, max_length=80)
    city: str = Field(min_length=2, max_length=80)
    zone: str | None = Field(default=None, max_length=80)
    address: str | None = Field(default=None, max_length=160)
    phone: str | None = Field(default=None, max_length=30)
    base_currency: str | None = Field(default=None, min_length=3, max_length=3)
    company_type: str | None = None
    owner_name: str | None = Field(default=None, max_length=120)
    nit: str | None = Field(default=None, max_length=30)
    bio: str | None = Field(default=None, max_length=500)


class AccountUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    bio: str | None = Field(default=None, max_length=500)
    avatar_key: str | None = Field(default=None, max_length=200)
    show_activity: bool | None = None
    phone: str | None = Field(default=None, max_length=30)
    address: str | None = Field(default=None, max_length=160)
    region: str | None = Field(default=None, max_length=80)
    city: str | None = Field(default=None, min_length=2, max_length=80)
    zone: str | None = Field(default=None, max_length=80)
    country: str | None = Field(default=None, min_length=2, max_length=60)
    email: str | None = Field(default=None, max_length=160)
    document_type: str | None = None
    document_number: str | None = None

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        if v is not None and ("@" not in v or " " in v or len(v) < 5):
            raise ValueError("Correo no valido")
        return v


class LedgerManualIn(BaseModel):
    kind: str
    amount: str
    currency: str | None = None
    note: str = Field(default="", max_length=200)


class AdminIn(BaseModel):
    email: str = Field(max_length=160)
    password: str = Field(min_length=10, max_length=128)
    name: str = Field(min_length=2, max_length=120)
    subscribe_notifications: bool = False

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        if "@" not in v or " " in v:
            raise ValueError("Correo no valido")
        return v.strip().lower()


class AdminPatch(BaseModel):
    active: bool


class ReviewIn(BaseModel):
    target_type: str
    target_id: str = Field(min_length=1, max_length=200)
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=500)


class UploadIn(BaseModel):
    content_type: str
    size: int = Field(ge=1)
