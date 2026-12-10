"""Vinculaciones entre empresa organizadora y proveedor (hospedaje o transporte)."""
from __future__ import annotations

from .auth import AuthContext
from .errors import DuplicateError, ForbiddenError, InvalidStateError, NotFoundError, ValidationError
from .repository import ConditionFailed
from .text import now_iso


def link_id(event_id: str, provider_id: str) -> str:
    return f"{event_id}#{provider_id}"


class LinkService:
    def __init__(self, container):
        self.c = container

    def request(self, ctx: AuthContext, event_id: str, provider_id: str) -> dict:
        c = self.c
        event = c.repo("events").get(event_id)
        if not event:
            raise NotFoundError("Evento no encontrado")
        if event["company_id"] != ctx.company_id:
            raise ForbiddenError("Solo la empresa duena del evento puede solicitar vinculaciones")
        provider = c.repo("users").get(provider_id)
        if not provider or provider.get("company_type") not in ("LODGING", "TRANSPORT"):
            raise NotFoundError("Proveedor no encontrado")
        if not provider.get("city_zone") or provider["city_zone"] != event.get("city_zone"):
            raise ValidationError("Solo se pueden vincular proveedores de la misma ciudad y zona del evento")
        item = {"id": link_id(event_id, provider_id), "event_id": event_id, "event_title": event["title"],
                "requester_company_id": ctx.company_id, "provider_company_id": provider_id,
                "provider_type": provider["company_type"], "status": "PENDING", "created_at": now_iso()}
        try:
            c.repo("links").put_new(item)
        except ConditionFailed as exc:
            raise DuplicateError("Ya existe una solicitud para este evento y proveedor") from exc
        organizer = c.repo("users").get(ctx.company_id) or {}
        c.notifier.link_requested(item, event, organizer.get("name", ""),
                                  f"{event.get('city', '')} / {event.get('zone', '')}")
        c.audit.log(ctx.company_id, ctx.user_id, "LINK_REQUESTED", {"event_id": event_id, "provider": provider_id})
        return item

    def decide(self, ctx: AuthContext, lid: str, accept: bool, provider_type: str) -> dict:
        c = self.c
        link = c.repo("links").get(lid)
        if not link or link["provider_company_id"] != ctx.company_id:
            raise NotFoundError("Vinculacion no encontrada")
        if link["provider_type"] != provider_type:
            raise ForbiddenError("La vinculacion no corresponde a este tipo de empresa")
        new = "ACCEPTED" if accept else "REJECTED"
        try:
            link = c.repo("links").update(
                lid, expr="SET #s = :n, decided_by = :u, decided_at = :t", names={"#s": "status"},
                condition="#s = :p", values={":n": new, ":p": "PENDING", ":u": ctx.user_id, ":t": now_iso()})
        except ConditionFailed as exc:
            raise InvalidStateError("La vinculacion ya fue decidida") from exc
        event = c.repo("events").get(link["event_id"]) or {"title": link.get("event_title", "")}
        provider = c.repo("users").get(ctx.company_id) or {}
        c.notifier.link_decided(link, event, provider.get("name", ""))
        c.audit.log(ctx.company_id, ctx.user_id, f"LINK_{new}", {"link_id": lid})
        return link

    def inbox(self, ctx: AuthContext, provider_type: str, status: str | None = None) -> list[dict]:
        items = [l for l in self.c.repo("links").by_provider(ctx.company_id, status)
                 if l["provider_type"] == provider_type]
        return sorted(items, key=lambda l: l["created_at"], reverse=True)

    def sent(self, ctx: AuthContext) -> list[dict]:
        return self.c.repo("links").by_requester(ctx.company_id)
