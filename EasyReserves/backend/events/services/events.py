from __future__ import annotations

import csv
import io
from decimal import Decimal

from shared.auth import AuthContext
from shared.errors import (DuplicateError, ForbiddenError, InvalidStateError, NotFoundError,
                           ValidationError)
from shared.money import Money, dec
from shared.pricing import PLANS, default_discounts, validate_percent
from shared.repository import ConditionFailed
from shared.text import city_zone_key, fold, iso_utc, now_iso, parse_utc
from shared.waitlist import WaitlistService
from uuid import uuid4

PUBLIC_FIELDS = ("id", "title", "category", "date", "country", "region", "city", "zone", "location", "price", "currency",
                 "capacity", "reserved", "status", "description", "discounts", "image_key", "company_id")


def _discounts(raw: dict | None) -> dict:
    out = default_discounts()
    for kind, value in (raw or {}).items():
        key = kind.upper()
        if key not in PLANS:
            raise ValidationError(f"Modalidad desconocida: {kind}")
        out[key] = validate_percent(value, f"descuento de {PLANS[key].label}")
    return out


def _price(value) -> str:
    try:
        price = dec(value)
    except Exception as exc:
        raise ValidationError("El precio no es valido") from exc
    if price < 0:
        raise ValidationError("El precio no puede ser negativo")
    return format(price, "f")


def _capacity(value) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, str)) or not str(value).strip().lstrip("+").isdigit():
        raise ValidationError("La capacidad debe ser un entero positivo")
    n = int(value)
    if n <= 0:
        raise ValidationError("La capacidad debe ser un entero positivo")
    return n


def public_event(e: dict, company_name: str | None = None) -> dict:
    out = {k: e.get(k) for k in PUBLIC_FIELDS}
    out["remaining"] = max(0, e["capacity"] - e["reserved"])
    out["discounts"] = {**default_discounts(), **(e.get("discounts") or {})}
    if company_name is not None:
        out["company_name"] = company_name
    return out


class EventService:
    def __init__(self, container):
        self.c = container

    def _own(self, ctx: AuthContext, event_id: str) -> dict:
        event = self.c.repo("events").get(event_id)
        if not event:
            raise NotFoundError("Evento no encontrado")
        if event["company_id"] != ctx.company_id:
            raise ForbiddenError("El evento pertenece a otra empresa")
        return event

    # ---- catalogo publico ------------------------------------------------------
    def search(self, *, q="", category="", city="", min_price=None, max_price=None, order="date") -> list[dict]:
        now = iso_utc(parse_utc(now_iso()))
        repo = self.c.repo("events")
        items = repo.by_category(category, now) if category else repo.upcoming(now)
        items = [e for e in items if e["status"] == "PUBLISHED"]
        if city:
            items = [e for e in items if fold(e.get("city")) == fold(city)]
        if q:
            needle = fold(q)
            items = [e for e in items if needle in fold(f"{e['title']} {e.get('description', '')} {e['category']} {e.get('city', '')}")]
        if min_price not in (None, ""):
            items = [e for e in items if dec(e["price"]) >= dec(min_price)]
        if max_price not in (None, ""):
            items = [e for e in items if dec(e["price"]) <= dec(max_price)]
        if order == "price":
            items.sort(key=lambda e: dec(e["price"]))
        elif order == "popularity":
            items.sort(key=lambda e: (-e["reserved"], e["date"]))
        else:
            items.sort(key=lambda e: e["date"])
        return [public_event(e) for e in items]

    def detail(self, event_id: str) -> dict:
        e = self.c.repo("events").get(event_id)
        if not e or e["status"] != "PUBLISHED":
            raise NotFoundError("Evento no disponible")
        company = self.c.repo("users").get(e["company_id"]) or {}
        return public_event(e, company.get("name"))

    # ---- gestion -----------------------------------------------------------------
    def create(self, ctx: AuthContext, body) -> dict:
        when = parse_utc(body.date)
        if when <= parse_utc(now_iso()):
            raise ValidationError("La fecha del evento debe ser futura")
        currency = Money.of(0, body.currency).currency
        item = {"id": uuid4().hex[:16], "company_id": ctx.company_id, "title": body.title.strip(),
                "category": body.category.strip(), "date": iso_utc(when), "country": body.country.strip(), "region": (body.region or "").strip() or None,
                "city": body.city.strip(), "zone": body.zone.strip(), "location": body.location.strip(),
                "city_zone": city_zone_key(body.country, body.city, body.zone), "price": _price(body.price),
                "currency": currency, "capacity": _capacity(body.capacity), "reserved": 0, "status": "PUBLISHED",
                "description": body.description.strip(), "discounts": _discounts(body.discounts),
                "image_key": body.image_key, "created_at": now_iso()}
        self.c.repo("events").put_new(item)
        self.c.audit.log(ctx.company_id, ctx.user_id, "EVENT_CREATED", {"event_id": item["id"]})
        return public_event(item)

    def update(self, ctx: AuthContext, event_id: str, body) -> dict:
        event = self._own(ctx, event_id)
        data = body.model_dump(exclude_unset=True, exclude_none=True)
        if "date" in data:
            when = parse_utc(data["date"])
            if when <= parse_utc(now_iso()):
                raise ValidationError("La fecha del evento debe ser futura")
            data["date"] = iso_utc(when)
        if "price" in data:
            data["price"] = _price(data["price"])
        if "discounts" in data:
            data["discounts"] = {**(event.get("discounts") or default_discounts()), **_discounts(data["discounts"])}
        raised = False
        if "capacity" in data:
            data["capacity"] = _capacity(data["capacity"])
            if data["capacity"] < event["reserved"]:
                raise ValidationError(f"La capacidad no puede ser menor que los cupos reservados ({event['reserved']})")
            raised = data["capacity"] > event["capacity"]
        if not data:
            return public_event(event)
        names = {f"#f{i}": k for i, k in enumerate(data)}
        expr = "SET " + ", ".join(f"#f{i} = :v{i}" for i in range(len(data)))
        values = {f":v{i}": v for i, v in enumerate(data.values())}
        cond = None
        if "capacity" in data:  # evita bajar la capacidad por debajo de lo reservado si hubo una reserva en paralelo
            cond = "reserved <= :newcap"
            values[":newcap"] = data["capacity"]
        try:
            updated = self.c.repo("events").update(event_id, expr=expr, names=names, values=values, condition=cond)
        except ConditionFailed as exc:
            raise ValidationError("La capacidad no puede ser menor que los cupos reservados") from exc
        if raised:
            WaitlistService(self.c).promote(event_id)
            updated = self.c.repo("events").get(event_id)
        self.c.audit.log(ctx.company_id, ctx.user_id, "EVENT_UPDATED", {"event_id": event_id, "fields": sorted(data)})
        return public_event(updated)

    def unpublish(self, ctx: AuthContext, event_id: str) -> dict:
        self._own(ctx, event_id)
        try:
            e = self.c.repo("events").update(event_id, expr="SET #s = :u", names={"#s": "status"},
                                             condition="#s = :p", values={":u": "UNPUBLISHED", ":p": "PUBLISHED"})
        except ConditionFailed as exc:
            raise InvalidStateError("El evento ya esta despublicado") from exc
        self.c.audit.log(ctx.company_id, ctx.user_id, "EVENT_UNPUBLISHED", {"event_id": event_id})
        return public_event(e)

    def mine(self, ctx: AuthContext) -> list[dict]:
        return [public_event(e) for e in self.c.repo("events").by_company(ctx.company_id)]

    def dashboard(self, ctx: AuthContext) -> dict:
        events = self.c.repo("events").by_company(ctx.company_id)
        bookings = self.c.repo("bookings").by_company(ctx.company_id)
        by_status: dict[str, int] = {}
        sales: dict[str, Decimal] = {}
        for b in bookings:
            by_status[b["status"]] = by_status.get(b["status"], 0) + 1
            if b["status"] in ("CONFIRMED", "COMPLETED"):
                sales[b["currency"]] = sales.get(b["currency"], Decimal(0)) + dec(b["total"])
        attendees = sum(b["quantity"] for b in bookings if b["status"] in ("CONFIRMED", "COMPLETED"))
        return {"events": {"total": len(events), "published": sum(1 for e in events if e["status"] == "PUBLISHED"),
                           "capacity": sum(e["capacity"] for e in events),
                           "reserved": sum(e["reserved"] for e in events)},
                "bookings": by_status, "attendees": attendees,
                "sales": {k: format(v, "f") for k, v in sales.items()}}

    def export_csv(self, ctx: AuthContext) -> str:
        buf = io.StringIO(newline="")
        w = csv.writer(buf, lineterminator="\r\n")
        w.writerow(["Id", "Titulo", "Categoria", "Fecha", "Ciudad", "Zona", "Precio", "Moneda", "Capacidad",
                    "Reservados", "Estado"])
        for e in self.c.repo("events").by_company(ctx.company_id):
            w.writerow([e["id"], e["title"], e["category"], e["date"], e["city"], e["zone"], e["price"],
                        e["currency"], e["capacity"], e["reserved"], e["status"]])
        return "\ufeff" + buf.getvalue()

    # ---- codigos promocionales --------------------------------------------------------
    def add_promo(self, ctx: AuthContext, event_id: str, body) -> dict:
        self._own(ctx, event_id)
        code = body.code
        if code != code.strip():
            raise ValidationError("El codigo no puede empezar ni terminar con espacios")
        if not code:
            raise ValidationError("El codigo es obligatorio")
        pct = 100 if body.free else validate_percent(body.percent if body.percent is not None else 0,
                                                     "descuento del codigo")
        item = {"event_id": event_id, "code": code, "percent": pct, "uses": 0, "created_at": now_iso()}
        try:
            self.c.repo("promo_codes").put_new(item)  # distingue mayusculas y simbolos: comparacion exacta
        except ConditionFailed as exc:
            raise DuplicateError("Ya existe un codigo identico en este evento") from exc
        self.c.audit.log(ctx.company_id, ctx.user_id, "PROMO_CREATED", {"event_id": event_id, "percent": pct})
        return item

    def list_promos(self, ctx: AuthContext, event_id: str) -> list[dict]:
        self._own(ctx, event_id)
        return self.c.repo("promo_codes").by_event(event_id)

    def delete_promo(self, ctx: AuthContext, event_id: str, code: str) -> None:
        self._own(ctx, event_id)
        if not self.c.repo("promo_codes").get(event_id, code):
            raise NotFoundError("Codigo no encontrado")
        self.c.repo("promo_codes").delete(event_id, code)
        self.c.audit.log(ctx.company_id, ctx.user_id, "PROMO_DELETED", {"event_id": event_id})
