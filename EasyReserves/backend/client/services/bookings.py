from __future__ import annotations

import hashlib
import secrets
from uuid import uuid4

from shared.auth import AuthContext
from shared.errors import (CapacityExceededError, ForbiddenError, InvalidStateError, NotFoundError,
                           PromoInvalidError, ValidationError)
from shared.money import Money
from shared.pricing import plan_for
from shared.repository import ConditionFailed, TransactionFailed
from shared.text import iso_utc, now_iso, parse_utc
from shared.users_util import base_currency
from shared.waitlist import WaitlistService, event_reserve_op, promo_use_op, sale_entry

from .packages import PackageService

PUBLIC = ("id", "ticket_code", "event_id", "event_title", "event_date", "quantity", "kind", "status", "currency",
          "total", "base_total", "discount_total", "event_total", "breakdown", "promo_code", "created_at",
          "company_id", "has_document", "promoted_at")


def public_booking(b: dict) -> dict:
    return {k: b[k] for k in PUBLIC if k in b}


class BookingService:
    def __init__(self, container):
        self.c = container
        self.packages = PackageService(container)
        self.waitlist = WaitlistService(container)

    # ---- helpers ----------------------------------------------------------------
    def _customer(self, ctx: AuthContext) -> dict:
        user = self.c.repo("users").get(ctx.user_id)
        if not user or user.get("role") != "CLIENT":
            raise ForbiddenError("Se requiere una cuenta de cliente")
        return user

    def _event(self, event_id: str) -> dict:
        event = self.c.repo("events").get(event_id)
        if not event or event["status"] != "PUBLISHED" or parse_utc(event["date"]) <= parse_utc(now_iso()):
            raise NotFoundError("Evento no disponible")
        return event

    def _promo(self, event_id: str, code: str | None) -> dict | None:
        if code is None or code == "":
            return None
        item = self.c.repo("promo_codes").get(event_id, code) if code == code.strip() else None
        if not item:  # comparacion exacta: distingue mayusculas y simbolos
            raise PromoInvalidError("El codigo promocional no existe o no pertenece a este evento")
        return item

    def validate_promo(self, ctx: AuthContext, event_id: str, code: str, quantity: int | None, kind: str) -> dict:
        event = self._event(event_id)
        promo = self._promo(event_id, code)
        if not promo:
            raise PromoInvalidError("Indica un codigo")
        out = {"valid": True, "code": promo["code"], "percent": promo["percent"], "free": promo["percent"] == 100}
        if quantity:
            plan_for(kind).validate(quantity)
            out["preview"] = self.c.pricing.event_quote(Money.of(event["price"], event["currency"]), quantity, kind,
                                                        event.get("discounts"), promo["percent"])
        return out

    def _pricing(self, event: dict, organizer: dict, body, services: list[dict], promo_pct: int):
        pkg = base_currency(organizer) if services else event["currency"]
        unit = Money.of(event["price"], event["currency"])
        snap = self.c.fx.snapshot([event["currency"], pkg])
        if unit.currency != pkg:
            unit_pkg, _ = self.c.fx.convert(unit, pkg, snap)
            if unit_pkg is None:
                raise ValidationError(f"Conversion no disponible de {unit.currency} a {pkg}")
            unit = unit_pkg
        lodging = next((s["package_amount"] for s in services if s["kind"] == "LODGING"), None)
        transport = next((s["package_amount"] for s in services if s["kind"] == "TRANSPORT"), None)
        return self.c.pricing.event_quote(unit, body.quantity, body.kind, event.get("discounts"), promo_pct,
                                          lodging, transport), pkg

    def _equivalent(self, customer: dict, total: str, currency: str) -> dict:
        target = customer.get("base_currency") or currency
        snap = self.c.fx.snapshot([currency, target])
        converted, rate = self.c.fx.convert(Money.of(total, currency), target, snap)
        return {"currency": target, "informative": True, "available": converted is not None,
                "total": converted.text if converted else None, "rate": format(rate, "f") if rate else None}

    # ---- cotizacion -------------------------------------------------------------------
    def quote(self, ctx: AuthContext, body) -> dict:
        customer = self._customer(ctx)
        event = self._event(body.event_id)
        organizer = self.c.repo("users").get(event["company_id"]) or {}
        promo = self._promo(event["id"], body.promo_code)
        plan_for(body.kind).validate(body.quantity)
        services = self.packages.resolve(event, organizer, body.quantity, body.lodging, body.transport,
                                         self.c.fx.snapshot)
        breakdown, pkg = self._pricing(event, organizer, body, services, promo["percent"] if promo else 0)
        return {"estimate": True, "breakdown": breakdown, "currency": pkg, "total": breakdown["total"],
                "remaining": event["capacity"] - event["reserved"],
                "services": [self._line_public(s, breakdown) for s in services],
                "equivalent": self._equivalent(customer, breakdown["total"], pkg),
                "note": "Estimacion informativa; no es un pago."}

    @staticmethod
    def _line_public(s: dict, breakdown: dict) -> dict:
        return {"kind": s["kind"], "item": s["item_name"], "units": s["units"], "nights": s.get("nights"),
                "amount": s["amount"].text, "currency": s["amount"].currency,
                "package_amount": s["package_amount"].text}

    # ---- reserva (flujo F2 y F3) -------------------------------------------------------------
    def create(self, ctx: AuthContext, body, key: str | None, integral: bool = False) -> tuple[dict, int]:
        try:
            return self._create(ctx, body, key, integral)
        except (ValidationError, CapacityExceededError, PromoInvalidError, NotFoundError):
            self.c.metrics.count("BookingsFailed")
            raise

    def _create(self, ctx: AuthContext, body, key: str | None, integral: bool) -> tuple[dict, int]:
        c = self.c
        customer = self._customer(ctx)
        event = self._event(body.event_id)
        key = (key or uuid4().hex).strip()[:100]
        booking_id = hashlib.sha256(f"{ctx.user_id}:{key}".encode()).hexdigest()[:32]
        existing = c.repo("bookings").get(booking_id)
        if existing:  # reintento idempotente
            return self._with_requests(existing), 200
        plan_for(body.kind).validate(body.quantity)
        organizer = c.repo("users").get(event["company_id"]) or {}
        promo = self._promo(event["id"], body.promo_code)
        promo_pct = promo["percent"] if promo else 0
        services = (self.packages.resolve(event, organizer, body.quantity, getattr(body, "lodging", None),
                                          getattr(body, "transport", None), c.fx.snapshot) if integral else [])
        if integral and not services:
            raise ValidationError("Elige al menos un hospedaje o un transporte para la reserva integral")
        breakdown, pkg = self._pricing(event, organizer, body, services, promo_pct)
        snapshot = c.fx.snapshot([event["currency"], pkg, customer.get("base_currency")]
                                 + [s["amount"].currency for s in services])
        if body.document_type or body.document_number:
            if not (body.document_type and body.document_number):
                raise ValidationError("Indica tipo y numero de documento")
            c.vault.put(ctx.user_id, body.document_type, body.document_number)
        has_doc = bool(body.document_number)
        booking = {"id": booking_id, "ticket_code": "ER-" + secrets.token_hex(5).upper(), "event_id": event["id"],
                   "event_title": event["title"], "event_date": event["date"], "company_id": event["company_id"],
                   "customer_id": ctx.user_id, "customer_name": customer.get("name"),
                   "customer_email": customer.get("email"), "quantity": body.quantity, "kind": body.kind.upper(),
                   "status": "CONFIRMED", "currency": pkg, "total": breakdown["total"],
                   "base_total": breakdown["base_total"], "discount_total": breakdown["discount_total"],
                   "event_total": breakdown["event_total"], "breakdown": breakdown,
                   "promo_code": promo["code"] if promo else None, "fx_snapshot": snapshot,
                   "idempotency_key": key, "has_document": has_doc, "created_at": now_iso()}
        if event["capacity"] - event["reserved"] < body.quantity:
            return self._no_capacity(booking, event, getattr(body, "waitlist", False) and not integral)
        requests = [self._request_item(booking, event, s, promo_pct) for s in services]
        ops = [event_reserve_op(c, event, body.quantity),
               c.repo("bookings").t_put(booking, condition="attribute_not_exists(id)"),
               c.accounting.put_op(sale_entry(c, booking, organizer))]
        if promo:
            ops.append(promo_use_op(c, event["id"], promo["code"]))
        ops += [c.repo("service_requests").t_put(r) for r in requests]
        try:
            c.transact(ops)
        except TransactionFailed:
            again = c.repo("bookings").get(booking_id)
            if again:  # una peticion identica gano la carrera
                return self._with_requests(again), 200
            fresh = c.repo("events").get(event["id"]) or event
            if fresh["status"] != "PUBLISHED":
                raise NotFoundError("Evento no disponible") from None
            return self._no_capacity(booking, fresh, getattr(body, "waitlist", False) and not integral)
        c.metrics.count("BookingsCreated")
        remaining = event["capacity"] - event["reserved"] - body.quantity
        c.notifier.booking_confirmed(booking, event, customer, remaining)
        for r in requests:
            c.notifier.service_request_received(r, event, customer.get("name", ""))
        return self._with_requests(booking, requests), 201

    def _no_capacity(self, booking: dict, event: dict, allow_waitlist: bool) -> tuple[dict, int]:
        if not allow_waitlist:
            raise CapacityExceededError("No hay cupos suficientes para esta reserva")
        booking = {**booking, "status": "WAITLIST"}
        for k in ("event_total",):
            booking.pop(k, None)
        try:  # sin tocar reserved: la reserva solo guarda su lugar en la cola
            self.c.repo("bookings").put_new(booking)
        except ConditionFailed:
            return self._with_requests(self.c.repo("bookings").get(booking["id"])), 200
        self.c.metrics.count("WaitlistAdded")
        position = self.waitlist.position(booking)
        self.c.notifier.booking_waitlisted(booking, event, position)
        return {**public_booking(booking), "waitlist_position": position}, 202

    def _request_item(self, booking: dict, event: dict, s: dict, promo_pct: int) -> dict:
        client_amount = s["package_amount"] - s["package_amount"].pct(promo_pct)
        item = {"id": uuid4().hex[:16], "booking_id": booking["id"], "event_id": event["id"],
                "customer_id": booking["customer_id"], "organizer_company_id": event["company_id"],
                "provider_company_id": s["provider"], "kind": s["kind"], "item_id": s["item_id"],
                "item_name": s["item_name"], "nights": s.get("nights"), "units": s["units"],
                "amount": s["amount"].text, "currency": s["amount"].currency,
                "package_amount": s["package_amount"].text, "package_currency": s["package_amount"].currency,
                "client_amount": client_amount.text, "discount_pct": promo_pct, "promo_code": booking.get("promo_code"),
                "rate": format(s["rate"], "f"), "fx_snapshot": s["snapshot"], "status": "PENDING",
                "created_at": now_iso()}
        return {k: v for k, v in item.items() if v is not None}

    def _with_requests(self, booking: dict, requests: list[dict] | None = None) -> dict:
        out = public_booking(booking)
        if booking["status"] == "WAITLIST":
            out["waitlist_position"] = self.waitlist.position(booking)
        reqs = requests if requests is not None else self.c.repo("service_requests").by_booking(booking["id"])
        if reqs:
            out["service_requests"] = [self.public_request(r) for r in reqs]
        return out

    @staticmethod
    def public_request(r: dict) -> dict:
        return {k: r.get(k) for k in ("id", "booking_id", "event_id", "kind", "item_name", "nights", "units",
                                      "amount", "currency", "client_amount", "package_currency", "status",
                                      "created_at", "provider_company_id")}

    # ---- consulta ------------------------------------------------------------------------------
    def history(self, ctx: AuthContext, status: str = "", q: str = "") -> list[dict]:
        from shared.text import fold
        items = self.c.repo("bookings").by_customer(ctx.user_id)
        if status:
            items = [b for b in items if b["status"] == status.upper()]
        if q:
            n = fold(q)
            items = [b for b in items if n in fold(f"{b.get('event_title')} {b['ticket_code']} {b['kind']}")]
        out = []
        for b in items:
            row = public_booking(b)
            if b["status"] == "WAITLIST":
                row["waitlist_position"] = self.waitlist.position(b)
            out.append(row)
        return out

    def get(self, ctx: AuthContext, booking_id: str) -> dict:
        return self._with_requests(self._own(ctx, booking_id))

    def _own(self, ctx: AuthContext, booking_id: str) -> dict:
        b = self.c.repo("bookings").get(booking_id)
        if not b:
            raise NotFoundError("Reserva no encontrada")
        if b["customer_id"] != ctx.user_id:
            raise ForbiddenError("La reserva pertenece a otro cliente")
        return b

    def ticket(self, ctx: AuthContext, booking_id: str) -> dict:
        b = self._own(ctx, booking_id)
        event = self.c.repo("events").get(b["event_id"]) or {}
        company = self.c.repo("users").get(b["company_id"]) or {}
        # el tiquete nunca expone el documento personal
        return {"ticket_code": b["ticket_code"], "booking_id": b["id"], "event_id": b["event_id"],
                "event": b.get("event_title"), "date": b.get("event_date"), "location": event.get("location"),
                "company": company.get("name"), "customer": b.get("customer_name"), "quantity": b["quantity"],
                "kind": b["kind"], "status": b["status"], "total": b["total"], "currency": b["currency"]}

    def service_requests(self, ctx: AuthContext) -> list[dict]:
        return [self.public_request(r) for r in self.c.repo("service_requests").by_customer(ctx.user_id)]

    # ---- cancelacion (flujo F6) ------------------------------------------------------------------------
    def cancel(self, ctx: AuthContext, booking_id: str) -> dict:
        c = self.c
        b = self._own(ctx, booking_id)
        if b["status"] not in ("CONFIRMED", "WAITLIST"):
            raise InvalidStateError("Solo se pueden cancelar reservas confirmadas o en lista de espera")
        event = c.repo("events").get(b["event_id"]) or {"title": b.get("event_title"), "date": b.get("event_date")}
        if b["status"] == "WAITLIST":  # salir de la cola: no hay cupos ni asientos que revertir
            try:
                c.repo("bookings").update(booking_id, expr="SET #s = :x, cancelled_at = :t", names={"#s": "status"},
                                          condition="#s = :w", values={":x": "CANCELLED", ":w": "WAITLIST", ":t": now_iso()})
            except ConditionFailed as exc:
                raise InvalidStateError("La reserva ya cambio de estado") from exc
            return {**public_booking(b), "status": "CANCELLED"}
        organizer = c.repo("users").get(b["company_id"]) or {}
        base, snap = base_currency(organizer), b.get("fx_snapshot")
        ops = [c.repo("bookings").t_update(booking_id, expr="SET #s = :x, cancelled_at = :t", names={"#s": "status"},
                                           condition="#s = :ok", values={":x": "CANCELLED", ":ok": "CONFIRMED", ":t": now_iso()}),
               c.repo("events").t_update(b["event_id"], expr="SET reserved = reserved - :q", condition="reserved >= :q",
                                         values={":q": b["quantity"]}),
               c.accounting.put_op(c.accounting.build(  # asiento de reverso, nunca borrado
                   b["company_id"], "CANCELLATION", Money.of(b.get("event_total", b["total"]), b["currency"]),
                   base_currency=base, snapshot=snap, booking_id=booking_id, promo_code=b.get("promo_code"),
                   breakdown=b.get("breakdown"), note="Reverso por cancelacion"))]
        for r in c.repo("service_requests").by_booking(booking_id):
            if r["status"] in ("REJECTED", "CANCELLED"):
                continue
            ops.append(c.repo("service_requests").t_update(r["id"], expr="SET #s = :x", names={"#s": "status"},
                                                           condition="#s = :cur", values={":x": "CANCELLED", ":cur": r["status"]}))
            if r["status"] == "ACCEPTED":  # se devuelve lo que el cliente realmente pago
                ops.append(c.accounting.put_op(c.accounting.build(
                    b["company_id"], "CANCELLATION", Money.of(r["client_amount"], r["package_currency"]),
                    base_currency=base, snapshot=r.get("fx_snapshot"), booking_id=booking_id, ref=r["id"],
                    note="Reverso de servicio cancelado")))
        try:
            c.transact(ops)
        except TransactionFailed as exc:
            raise InvalidStateError("La reserva ya cambio de estado") from exc
        cancelled = {**b, "status": "CANCELLED"}
        c.notifier.booking_cancelled(cancelled, event)
        self.waitlist.promote(b["event_id"])
        return self._with_requests(cancelled)
