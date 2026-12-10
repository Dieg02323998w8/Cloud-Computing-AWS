"""Bitacora de acciones. Sin datos personales sensibles."""
from __future__ import annotations

import time
from uuid import uuid4

from .text import now_iso


class AuditService:
    TTL_DAYS = 730

    def __init__(self, container):
        self.c = container

    def log(self, company_id: str, actor_id: str, action: str, detail: dict | None = None) -> dict:
        ts = now_iso()
        entry_id = uuid4().hex[:12]
        item = {"company_id": company_id, "sk": f"{ts}#{entry_id}", "id": entry_id, "ts": ts,
                "actor_id": actor_id, "action": action, "detail": detail or {},
                "ttl": int(time.time()) + self.TTL_DAYS * 86400}
        try:
            self.c.repo("audit_log").put(item)
        except Exception:  # la bitacora nunca debe tumbar la operacion de negocio
            self.c.metrics.count("AuditFailures")
        return item

    def by_company(self, company_id: str, *, action: str | None = None, actor_id: str | None = None,
                   since: str | None = None, until: str | None = None, newest_first: bool = True,
                   limit: int = 200) -> list[dict]:
        rng = None
        if since and until:
            rng = ("between", since, until + "~")
        elif since:
            rng = ("gte", since)
        elif until:
            rng = ("lte", until + "~")
        items = self.c.repo("audit_log").query(company_id, range_cond=rng, forward=not newest_first)
        if action:
            items = [i for i in items if i["action"] == action]
        if actor_id:
            items = [i for i in items if i["actor_id"] == actor_id]
        return [self._public(i) for i in items[:limit]]

    def by_actor(self, actor_id: str, limit: int = 200) -> list[dict]:
        items = self.c.repo("audit_log").query(actor_id, index="actor-index", forward=False, limit=limit)
        return [self._public(i) for i in items]

    @staticmethod
    def _public(i: dict) -> dict:
        return {k: i.get(k) for k in ("id", "ts", "actor_id", "action", "detail")}
