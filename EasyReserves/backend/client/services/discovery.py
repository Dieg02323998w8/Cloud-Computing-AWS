from __future__ import annotations

import time

from shared.auth import AuthContext
from shared.errors import NotFoundError
from shared.pricing import default_discounts
from shared.text import fold, iso_utc, now_iso, parse_utc

CATEGORY_WEIGHT, CITY_WEIGHT, MAX_RECOMMENDATIONS = 4, 3, 10


def event_card(e: dict) -> dict:
    return {"id": e["id"], "title": e["title"], "category": e["category"], "date": e["date"], "city": e.get("city"),
            "zone": e.get("zone"), "price": e["price"], "currency": e["currency"], "image_key": e.get("image_key"),
            "remaining": max(0, e["capacity"] - e["reserved"]), "status": e["status"],
            "discounts": {**default_discounts(), **(e.get("discounts") or {})}}


class DiscoveryService:
    POPULAR_TTL = 60

    def __init__(self, container):
        self.c = container

    def _upcoming(self) -> list[dict]:
        return [e for e in self.c.repo("events").upcoming(iso_utc(parse_utc(now_iso()))) if e["status"] == "PUBLISHED"]

    # ---- sitios populares: calculado en servidor con cache corto -------------------
    def popular_places(self) -> list[dict]:
        cache = getattr(self.c, "_popular", None)
        if cache and time.time() - cache[0] < self.POPULAR_TTL:
            return cache[1]
        cities: dict[str, dict] = {}
        for e in self._upcoming():
            key = fold(e.get("city"))
            row = cities.setdefault(key, {"city": e.get("city"), "country": e.get("country"), "events": 0, "reservations": 0})
            row["events"] += 1
            row["reservations"] += e["reserved"]
        rows = sorted(cities.values(), key=lambda r: (-r["events"], -r["reservations"], fold(r["city"])))
        self.c._popular = (time.time(), rows)
        return rows

    # ---- recomendaciones: categorias reservadas x4, misma ciudad x3 ------------------
    def recommendations(self, ctx: AuthContext, category: str = "", limit: int = MAX_RECOMMENDATIONS) -> list[dict]:
        c = self.c
        user = c.repo("users").get(ctx.user_id) or {}
        mine = [b for b in c.repo("bookings").by_customer(ctx.user_id) if b["status"] != "CANCELLED"]
        booked_ids = {b["event_id"] for b in mine}
        categories = set()
        for eid in booked_ids:
            ev = c.repo("events").get(eid)
            if ev:
                categories.add(fold(ev["category"]))
        city = fold(user.get("city"))
        scored = []
        for e in self._upcoming():
            if e["id"] in booked_ids or e["reserved"] >= e["capacity"]:
                continue
            if category and fold(e["category"]) != fold(category):
                continue
            score = (CATEGORY_WEIGHT if fold(e["category"]) in categories else 0) + \
                    (CITY_WEIGHT if city and fold(e.get("city")) == city else 0)
            scored.append((score, e))
        scored.sort(key=lambda t: (-t[0], t[1]["date"]))
        return [{**event_card(e), "score": s} for s, e in scored[:limit]]

    def home(self, ctx: AuthContext) -> dict:
        c = self.c
        user = c.repo("users").get(ctx.user_id)
        if not user:
            raise NotFoundError("Completa tu perfil primero")
        bookings = c.repo("bookings").by_customer(ctx.user_id)
        counts: dict[str, int] = {}
        for b in bookings:
            counts[b["status"]] = counts.get(b["status"], 0) + 1
        now = iso_utc(parse_utc(now_iso()))
        upcoming = sorted((b for b in bookings if b["status"] == "CONFIRMED" and b["event_date"] >= now),
                          key=lambda b: b["event_date"])[:5]
        pending = sum(1 for r in c.repo("service_requests").by_customer(ctx.user_id) if r["status"] == "PENDING")
        return {"greeting": f"Hola, {user['name'].split()[0]}", "summary": {
                    "bookings": counts, "favorites": len(c.repo("favorites").for_user(ctx.user_id)),
                    "pending_service_requests": pending},
                "upcoming": [{"booking_id": b["id"], "event": b["event_title"], "date": b["event_date"],
                              "ticket_code": b["ticket_code"], "quantity": b["quantity"]} for b in upcoming],
                "recommendations": self.recommendations(ctx, limit=5)}


class FavoritesService:
    def __init__(self, container):
        self.c = container

    def list(self, ctx: AuthContext) -> list[dict]:
        out = []
        for f in self.c.repo("favorites").for_user(ctx.user_id):
            e = self.c.repo("events").get(f["event_id"])
            if e:
                out.append(event_card(e))
        return out

    def add(self, ctx: AuthContext, event_id: str) -> dict:
        e = self.c.repo("events").get(event_id)
        if not e or e["status"] != "PUBLISHED":
            raise NotFoundError("Evento no disponible")
        item = {"user_id": ctx.user_id, "event_id": event_id, "created_at": now_iso()}
        self.c.repo("favorites").put(item)
        return item

    def remove(self, ctx: AuthContext, event_id: str) -> None:
        self.c.repo("favorites").delete(ctx.user_id, event_id)
