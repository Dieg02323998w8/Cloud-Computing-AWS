from __future__ import annotations

from uuid import uuid4

from shared.auth import AuthContext
from shared.errors import ForbiddenError, NotFoundError, ValidationError
from shared.money import Money, dec
from shared.text import now_iso


def rate_text(value, currency: str) -> str:
    try:
        r = dec(value)
    except Exception as exc:
        raise ValidationError("La tarifa no es valida") from exc
    if r < 0:
        raise ValidationError("La tarifa no puede ser negativa")
    return Money.of(r, currency).text


class AccommodationService:
    def __init__(self, container):
        self.c = container

    def _own(self, ctx: AuthContext, acc_id: str) -> dict:
        a = self.c.repo("accommodations").get(acc_id)
        if not a:
            raise NotFoundError("Alojamiento no encontrado")
        if a["company_id"] != ctx.company_id:
            raise ForbiddenError("El alojamiento pertenece a otra empresa")
        return a

    def list(self, ctx: AuthContext) -> list[dict]:
        return self.c.repo("accommodations").by_company(ctx.company_id)

    def create(self, ctx: AuthContext, body) -> dict:
        company = self.c.repo("users").get(ctx.company_id) or {}
        if not company.get("city_zone"):
            raise ValidationError("La empresa necesita ciudad y zona para publicar alojamientos")
        cur = Money.of(0, body.currency).currency
        item = {"id": uuid4().hex[:16], "company_id": ctx.company_id, "name": body.name.strip(),
                "rate": rate_text(body.rate, cur), "currency": cur, "capacity": body.capacity,
                "photos": body.photos, "services": body.services, "description": body.description,
                "country": company.get("country"), "city": company.get("city"), "zone": company.get("zone"),
                "city_zone": company["city_zone"], "status": "PUBLISHED" if body.published else "DRAFT",
                "created_at": now_iso()}
        self.c.repo("accommodations").put_new(item)
        self.c.audit.log(ctx.company_id, ctx.user_id, "ACCOMMODATION_CREATED", {"id": item["id"]})
        return item

    def update(self, ctx: AuthContext, acc_id: str, body) -> dict:
        a = self._own(ctx, acc_id)
        data = body.model_dump(exclude_none=True)
        published = data.pop("published", None)
        if published is not None:
            data["status"] = "PUBLISHED" if published else "DRAFT"
        cur = data.get("currency", a["currency"]).upper()
        if "currency" in data:
            data["currency"] = Money.of(0, cur).currency
        if "rate" in data or "currency" in data:
            data["rate"] = rate_text(data.get("rate", a["rate"]), cur)
        a = {**a, **data}
        self.c.repo("accommodations").put(a)
        self.c.audit.log(ctx.company_id, ctx.user_id, "ACCOMMODATION_UPDATED", {"id": acc_id})
        return a

    def delete(self, ctx: AuthContext, acc_id: str) -> None:
        self._own(ctx, acc_id)
        self.c.repo("accommodations").delete(acc_id)
        self.c.audit.log(ctx.company_id, ctx.user_id, "ACCOMMODATION_REMOVED", {"id": acc_id})
