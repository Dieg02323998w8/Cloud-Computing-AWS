from __future__ import annotations

from shared.auth import CLIENT, AuthContext
from shared.errors import DuplicateError, ForbiddenError, NotFoundError, ValidationError
from shared.repository import ConditionFailed
from shared.text import fold, now_iso
from shared.users_util import public_profile


def _avg(reviews: list[dict]) -> dict:
    if not reviews:
        return {"count": 0, "average": None}
    return {"count": len(reviews), "average": round(sum(r["rating"] for r in reviews) / len(reviews), 2)}


class ProfileService:
    def __init__(self, container):
        self.c = container

    def search(self, q: str = "", kind: str = "") -> list[dict]:
        q, kind = fold(q), (kind or "").upper()
        out = []
        for u in self.c.repo("users").directory():
            if u.get("active") is False:
                continue
            p = public_profile(u)
            if kind and p["kind"] != kind:
                continue
            if q and q not in fold(f"{p['name']} {p['city']} {p['bio']}"):
                continue
            out.append(p)
        return sorted(out, key=lambda p: fold(p["name"]))[:100]

    def detail(self, uid: str) -> dict:
        c = self.c
        u = c.repo("users").get(uid)
        if not u or u["role"] not in ("CLIENT", "COMPANY_OWNER"):
            raise NotFoundError("Perfil no encontrado")
        p = public_profile(u)
        p["followers"] = len(c.repo("follows").followers(uid))
        p["rating"] = _avg(c.repo("reviews").for_target(uid))
        if u["role"] == CLIENT and u.get("show_activity"):  # la actividad solo se muestra si el cliente lo permitio
            bookings = [b for b in c.repo("bookings").by_customer(uid) if b["status"] in ("CONFIRMED", "COMPLETED")]
            p["activity"] = [{"event": b.get("event_title"), "date": b.get("event_date"), "status": b["status"]}
                             for b in bookings[:10]]
        return p


class FollowService:
    def __init__(self, container):
        self.c = container

    def follow(self, ctx: AuthContext, target: str) -> dict:
        if target == ctx.user_id:
            raise ValidationError("No puedes seguirte a ti mismo")
        if not self.c.repo("users").get(target):
            raise NotFoundError("Perfil no encontrado")
        item = {"follower_id": ctx.user_id, "followed_id": target, "created_at": now_iso()}
        self.c.repo("follows").put(item)
        return item

    def unfollow(self, ctx: AuthContext, target: str) -> None:
        self.c.repo("follows").delete(ctx.user_id, target)

    def following(self, ctx: AuthContext) -> list[dict]:
        out = []
        for f in self.c.repo("follows").following(ctx.user_id):
            u = self.c.repo("users").get(f["followed_id"])
            if u:
                out.append(public_profile(u))
        return out


class ReviewService:
    def __init__(self, container):
        self.c = container

    def _eligible(self, ctx: AuthContext, target_type: str, target_id: str) -> None:
        c = self.c
        if target_type == "EVENT":
            ok = any(b["event_id"] == target_id and b["status"] == "COMPLETED"
                     for b in c.repo("bookings").by_customer(ctx.user_id))
            if not ok:
                raise ForbiddenError("Solo puedes calificar eventos a los que asististe")
        elif target_type == "SERVICE":
            ok = any(r["provider_company_id"] == target_id and r["status"] == "ACCEPTED"
                     for r in c.repo("service_requests").by_customer(ctx.user_id))
            if not ok:
                raise ForbiddenError("Solo puedes calificar servicios aceptados")
        else:
            raise ValidationError("target_type debe ser EVENT o SERVICE")

    def create(self, ctx: AuthContext, body) -> dict:
        target_type = body.target_type.upper()
        self._eligible(ctx, target_type, body.target_id)
        item = {"target_id": body.target_id, "customer_id": ctx.user_id, "target_type": target_type,
                "rating": body.rating, "comment": body.comment.strip(), "created_at": now_iso()}
        try:
            self.c.repo("reviews").put(item, condition="attribute_not_exists(target_id)")
        except ConditionFailed as exc:
            raise DuplicateError("Ya calificaste este objetivo") from exc
        return item

    def list(self, target_id: str) -> dict:
        reviews = self.c.repo("reviews").for_target(target_id)
        public = [{"customer_id": r["customer_id"], "rating": r["rating"], "comment": r.get("comment", ""),
                   "created_at": r["created_at"], "target_type": r["target_type"]} for r in reviews]
        return {"target_id": target_id, "summary": _avg(reviews),
                "items": sorted(public, key=lambda r: r["created_at"], reverse=True)}
