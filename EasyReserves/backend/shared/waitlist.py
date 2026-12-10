"""Lista de espera: promocion por orden de llegada, omitiendo a quien no cabe (conserva su lugar)."""
from __future__ import annotations

from .money import Money
from .repository import TransactionFailed
from .text import now_iso
from .users_util import base_currency


def sale_entry(c, booking: dict, organizer: dict) -> dict:
    """Asiento SALE de una reserva en la contabilidad de la empresa organizadora."""
    return c.accounting.build(
        booking["company_id"], "SALE", Money.of(booking.get("event_total", booking["total"]), booking["currency"]),
        base_currency=base_currency(organizer), snapshot=booking.get("fx_snapshot"),
        booking_id=booking["id"], promo_code=booking.get("promo_code"), breakdown=booking.get("breakdown"))


def promo_use_op(c, event_id: str, code: str) -> dict:
    return c.repo("promo_codes").t_update(
        event_id, code, expr="SET uses = if_not_exists(uses, :z) + :one",
        condition="attribute_exists(code)", values={":z": 0, ":one": 1})


def event_reserve_op(c, event: dict, quantity: int) -> dict:
    """Escritura condicional: reserved nunca supera capacity (DynamoDB no permite aritmetica en la condicion)."""
    return c.repo("events").t_update(
        event["id"], expr="SET reserved = reserved + :q", names={"#s": "status", "#cap": "capacity"},
        condition="#cap = :cap AND reserved <= :lim AND #s = :pub",
        values={":q": quantity, ":cap": event["capacity"], ":lim": event["capacity"] - quantity, ":pub": "PUBLISHED"})


class WaitlistService:
    def __init__(self, container):
        self.c = container

    def queue(self, event_id: str) -> list[dict]:
        items = self.c.repo("bookings").by_event(event_id)
        return sorted((b for b in items if b["status"] == "WAITLIST"), key=lambda b: b["created_at"])

    def position(self, booking: dict) -> int:
        if booking["status"] != "WAITLIST":
            return 0
        return sum(1 for b in self.queue(booking["event_id"]) if b["created_at"] <= booking["created_at"])

    def promote(self, event_id: str) -> list[dict]:
        c = self.c
        event = c.repo("events").get(event_id)
        if not event or event["status"] != "PUBLISHED":
            return []
        organizer = c.repo("users").get(event["company_id"]) or {}
        promoted = []
        for booking in self.queue(event_id):
            if event["capacity"] - event["reserved"] < booking["quantity"]:
                continue  # no cabe: se omite y conserva su lugar
            ops = [
                c.repo("bookings").t_update(booking["id"], expr="SET #s = :ok, promoted_at = :t",
                                            names={"#s": "status"}, condition="#s = :w",
                                            values={":ok": "CONFIRMED", ":w": "WAITLIST", ":t": now_iso()}),
                event_reserve_op(c, event, booking["quantity"]),
                c.accounting.put_op(sale_entry(c, booking, organizer)),
            ]
            if booking.get("promo_code"):
                ops.append(promo_use_op(c, event_id, booking["promo_code"]))
            try:
                c.transact(ops)
            except TransactionFailed:
                event = c.repo("events").get(event_id) or event
                continue
            event = {**event, "reserved": event["reserved"] + booking["quantity"]}
            booking = {**booking, "status": "CONFIRMED"}
            promoted.append(booking)
            c.metrics.count("WaitlistPromoted")
            c.notifier.booking_promoted(booking, event)
        return promoted
