from __future__ import annotations

from shared.auth import AuthContext
from shared.errors import ForbiddenError, InvalidStateError, NotFoundError
from shared.repository import ConditionFailed
from shared.text import fold, now_iso
from shared.waitlist import WaitlistService


class AttendeeService:
    """Reservas, asistentes y lista de espera vistos por la empresa organizadora."""

    def __init__(self, container):
        self.c = container

    def _event(self, ctx: AuthContext, event_id: str) -> dict:
        event = self.c.repo("events").get(event_id)
        if not event:
            raise NotFoundError("Evento no encontrado")
        if event["company_id"] != ctx.company_id:
            raise ForbiddenError("El evento pertenece a otra empresa")
        return event

    def bookings(self, ctx: AuthContext, event_id: str, q: str = "", status: str = "") -> dict:
        self._event(ctx, event_id)
        items = self.c.repo("bookings").by_event(event_id)
        if status:
            items = [b for b in items if b["status"] == status.upper()]
        docs: dict[str, dict | None] = {}
        rows = []
        for b in sorted(items, key=lambda x: x["created_at"], reverse=True):
            if b["customer_id"] not in docs:  # el documento solo lo ve la empresa organizadora con una reserva
                docs[b["customer_id"]] = self.c.vault.get(b["customer_id"])
            doc = docs[b["customer_id"]]
            rows.append({"id": b["id"], "ticket_code": b["ticket_code"], "customer_id": b["customer_id"],
                         "customer_name": b.get("customer_name"), "customer_email": b.get("customer_email"),
                         "document": doc, "quantity": b["quantity"], "kind": b["kind"], "status": b["status"],
                         "total": b["total"], "currency": b["currency"], "created_at": b["created_at"]})
        total = len(rows)
        if q:
            needle = fold(q)
            rows = [r for r in rows if needle in fold(" ".join(str(v) for v in (
                r["customer_name"], r["customer_email"], r["ticket_code"], r["kind"], r["status"], r["quantity"],
                (r["document"] or {}).get("number", ""), (r["document"] or {}).get("type", ""))))]
        return {"items": rows, "count": len(rows), "total": total}

    def mark_attendance(self, ctx: AuthContext, event_id: str, booking_id: str) -> dict:
        self._event(ctx, event_id)
        booking = self.c.repo("bookings").get(booking_id)
        if not booking or booking["event_id"] != event_id:
            raise NotFoundError("Reserva no encontrada")
        try:
            updated = self.c.repo("bookings").update(
                booking_id, expr="SET #s = :done, attended_at = :t", names={"#s": "status"},
                condition="#s = :ok", values={":done": "COMPLETED", ":ok": "CONFIRMED", ":t": now_iso()})
        except ConditionFailed as exc:
            raise InvalidStateError("Solo se puede marcar asistencia en reservas confirmadas") from exc
        self.c.audit.log(ctx.company_id, ctx.user_id, "ATTENDANCE_MARKED", {"booking_id": booking_id})
        return updated

    def waitlist(self, ctx: AuthContext, event_id: str) -> list[dict]:
        self._event(ctx, event_id)
        return [{"id": b["id"], "customer_name": b.get("customer_name"), "quantity": b["quantity"],
                 "position": i + 1, "created_at": b["created_at"]}
                for i, b in enumerate(WaitlistService(self.c).queue(event_id))]
