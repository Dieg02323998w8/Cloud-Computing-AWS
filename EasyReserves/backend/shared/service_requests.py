"""Solicitudes de hospedaje y transporte: aceptar o rechazar con sus asientos contables."""
from __future__ import annotations

from .auth import AuthContext
from .errors import ForbiddenError, InvalidStateError, NotFoundError
from .money import Money
from .repository import ConditionFailed, TransactionFailed
from .text import now_iso
from .users_util import base_currency


class ServiceRequestService:
    def __init__(self, container):
        self.c = container

    def inbox(self, ctx: AuthContext, kind: str, status: str | None = None) -> list[dict]:
        items = [r for r in self.c.repo("service_requests").by_provider(ctx.company_id, status) if r["kind"] == kind]
        return sorted(items, key=lambda r: r["created_at"], reverse=True)

    def decide(self, ctx: AuthContext, request_id: str, accept: bool, kind: str) -> dict:
        c = self.c
        repo = c.repo("service_requests")
        req = repo.get(request_id)
        if not req or req["provider_company_id"] != ctx.company_id:
            raise NotFoundError("Solicitud no encontrada")
        if req["kind"] != kind:
            raise ForbiddenError("La solicitud no corresponde a este tipo de empresa")
        if req["status"] != "PENDING":
            raise InvalidStateError("La solicitud ya fue decidida")
        event = c.repo("events").get(req["event_id"]) or {"title": "", "date": ""}
        provider = c.repo("users").get(ctx.company_id) or {}
        customer = c.repo("users").get(req["customer_id"]) or {}
        new = "ACCEPTED" if accept else "REJECTED"
        status_op = repo.t_update(request_id, expr="SET #s = :n, decided_by = :u, decided_at = :t",
                                  names={"#s": "status"}, condition="#s = :p",
                                  values={":n": new, ":p": "PENDING", ":u": ctx.user_id, ":t": now_iso()})
        ops = [status_op]
        if accept:  # al rechazar no se crea ningun asiento
            organizer = c.repo("users").get(req["organizer_company_id"]) or {}
            acc, snap = c.accounting, req.get("fx_snapshot")
            original = Money.of(req["amount"], req["currency"])
            label = "Hospedaje" if kind == "LODGING" else "Transporte"
            entries = [
                acc.build(ctx.company_id, "SERVICE_INCOME", original, base_currency=base_currency(provider),
                          snapshot=snap, booking_id=req["booking_id"], ref=request_id,
                          note=f"{label}: ingreso del proveedor"),
                acc.build(req["organizer_company_id"], "SERVICE_EXPENSE", original,
                          base_currency=base_currency(organizer), snapshot=snap, booking_id=req["booking_id"],
                          ref=request_id, note=f"{label}: gasto del organizador"),
                acc.build(req["organizer_company_id"], "SERVICE_INCOME",
                          Money.of(req["client_amount"], req["package_currency"]),
                          base_currency=base_currency(organizer), snapshot=snap, booking_id=req["booking_id"],
                          promo_code=req.get("promo_code"), ref=request_id,
                          note=f"{label}: cobro al cliente (valor rebajado)"),
            ]
            ops += [acc.put_op(e) for e in entries]
        try:
            c.transact(ops)
        except TransactionFailed as exc:
            raise InvalidStateError("La solicitud ya fue decidida") from exc
        req = {**req, "status": new}
        c.notifier.service_decided(req, event, provider.get("name", ""))
        c.audit.log(ctx.company_id, ctx.user_id, f"SERVICE_{new}", {"request_id": request_id})
        return req

    def dashboard(self, ctx: AuthContext, kind: str) -> dict:
        requests = [r for r in self.c.repo("service_requests").by_provider(ctx.company_id) if r["kind"] == kind]
        links = [l for l in self.c.repo("links").by_provider(ctx.company_id) if l["provider_type"] == kind]
        count = lambda items, s: sum(1 for i in items if i["status"] == s)  # noqa: E731
        return {"requests": {s: count(requests, s) for s in ("PENDING", "ACCEPTED", "REJECTED", "CANCELLED")},
                "links": {s: count(links, s) for s in ("PENDING", "ACCEPTED", "REJECTED")},
                "total_requests": len(requests), "total_links": len(links)}
