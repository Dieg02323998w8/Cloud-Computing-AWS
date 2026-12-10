from __future__ import annotations

from shared.auth import AuthContext
from shared.errors import NotFoundError, ValidationError
from shared.links import LinkService
from shared.users_util import public_profile


class ProviderService:
    def __init__(self, container):
        self.c = container

    def search(self, ctx: AuthContext, kind: str, event_id: str | None = None) -> list[dict]:
        kind = (kind or "").upper()
        if kind not in ("LODGING", "TRANSPORT"):
            raise ValidationError("El tipo debe ser LODGING o TRANSPORT")
        if event_id:
            event = self.c.repo("events").get(event_id)
            if not event or event["company_id"] != ctx.company_id:
                raise NotFoundError("Evento no encontrado")
            place = event.get("city_zone")
        else:
            place = (self.c.repo("users").get(ctx.company_id) or {}).get("city_zone")
        if not place:  # las empresas sin zona no aparecen ni buscan
            return []
        links = {l["provider_company_id"]: l["status"] for l in self.c.repo("links").by_requester(ctx.company_id)
                 if not event_id or l["event_id"] == event_id}
        out = []
        for u in self.c.repo("users").providers(kind, place):
            p = public_profile(u)
            p["link_status"] = links.get(u["id"])
            out.append(p)
        return out

    def request_link(self, ctx: AuthContext, event_id: str, provider_id: str) -> dict:
        return LinkService(self.c).request(ctx, event_id, provider_id)

    def sent_links(self, ctx: AuthContext) -> list[dict]:
        return LinkService(self.c).sent(ctx)
