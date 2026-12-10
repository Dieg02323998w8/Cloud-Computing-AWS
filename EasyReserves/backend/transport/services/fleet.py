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


class FleetService:
    """Vehiculos y conductores de la empresa de transporte."""

    def __init__(self, container):
        self.c = container

    def _own(self, table: str, item_id: str, ctx: AuthContext) -> dict:
        item = self.c.repo(table).get(item_id)
        if not item:
            raise NotFoundError("Registro no encontrado")
        if item["company_id"] != ctx.company_id:
            raise ForbiddenError("El registro pertenece a otra empresa")
        return item

    # ---- vehiculos ---------------------------------------------------------------
    def vehicles(self, ctx: AuthContext) -> list[dict]:
        return self.c.repo("vehicles").by_company(ctx.company_id)

    def create_vehicle(self, ctx: AuthContext, body) -> dict:
        cur = Money.of(0, body.currency).currency
        item = {"id": uuid4().hex[:16], "company_id": ctx.company_id, "type": body.type.strip(),
                "capacity": body.capacity, "rate": rate_text(body.rate, cur), "currency": cur,
                "available": body.available, "created_at": now_iso()}
        self.c.repo("vehicles").put_new(item)
        self.c.audit.log(ctx.company_id, ctx.user_id, "VEHICLE_CREATED", {"id": item["id"]})
        return item

    def update_vehicle(self, ctx: AuthContext, vid: str, body) -> dict:
        v = self._own("vehicles", vid, ctx)
        data = body.model_dump(exclude_none=True)
        cur = data.get("currency", v["currency"]).upper()
        if "currency" in data:
            data["currency"] = Money.of(0, cur).currency
        if "rate" in data or "currency" in data:
            data["rate"] = rate_text(data.get("rate", v["rate"]), cur)
        v = {**v, **data}
        self.c.repo("vehicles").put(v)
        return v

    def delete_vehicle(self, ctx: AuthContext, vid: str) -> None:
        self._own("vehicles", vid, ctx)
        self.c.repo("vehicles").delete(vid)

    # ---- conductores (la licencia es dato personal: solo la ve la propia empresa) -------------
    def drivers(self, ctx: AuthContext) -> list[dict]:
        return self.c.repo("drivers").by_company(ctx.company_id)

    def create_driver(self, ctx: AuthContext, body) -> dict:
        if body.vehicle_id:
            self._own("vehicles", body.vehicle_id, ctx)
        item = {"id": uuid4().hex[:16], "company_id": ctx.company_id, "name": body.name.strip(),
                "license": body.license.strip(), "vehicle_id": body.vehicle_id, "active": body.active,
                "created_at": now_iso()}
        self.c.repo("drivers").put_new(item)
        self.c.audit.log(ctx.company_id, ctx.user_id, "DRIVER_CREATED", {"id": item["id"]})  # sin licencia
        return item

    def update_driver(self, ctx: AuthContext, did: str, body) -> dict:
        d = self._own("drivers", did, ctx)
        data = body.model_dump(exclude_none=True)
        if data.get("vehicle_id"):
            self._own("vehicles", data["vehicle_id"], ctx)
        d = {**d, **data}
        self.c.repo("drivers").put(d)
        return d

    def delete_driver(self, ctx: AuthContext, did: str) -> None:
        self._own("drivers", did, ctx)
        self.c.repo("drivers").delete(did)
