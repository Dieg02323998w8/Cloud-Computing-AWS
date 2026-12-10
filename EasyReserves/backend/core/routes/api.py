from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response

from shared.auth import CLIENT, OWNER, AuthContext
from shared.deps import authenticated, get_container, require
from shared.errors import NotFoundError
from shared.users_util import company_of

from ..models.schemas import (AccountIn, AccountUpdate, AdminIn, AdminPatch, LedgerManualIn, ReviewIn,
                              UploadIn)
from ..services.accounts import AccountService
from ..services.admins import CompanyAdminService
from ..services.community import FollowService, ProfileService, ReviewService
from ..services.media import MediaService

router = APIRouter(prefix="/core")
company = require("COMPANY_OWNER", "COMPANY_ADMIN")


# ---- cuentas y notificaciones ---------------------------------------------
@router.post("/accounts", status_code=201)
def create_account(body: AccountIn, c=Depends(get_container), ctx: AuthContext = Depends(authenticated)):
    return AccountService(c).create(ctx, body)


@router.get("/accounts/me")
def get_me(c=Depends(get_container), ctx: AuthContext = Depends(authenticated)):
    return AccountService(c).me(ctx)


@router.put("/accounts/me")
def update_me(body: AccountUpdate, c=Depends(get_container), ctx: AuthContext = Depends(authenticated)):
    return AccountService(c).update(ctx, body)


@router.get("/notifications/status")
def notification_status(c=Depends(get_container), ctx: AuthContext = Depends(authenticated)):
    return AccountService(c).notification_status(ctx)


@router.post("/notifications/resubscribe")
def resubscribe(c=Depends(get_container), ctx: AuthContext = Depends(authenticated)):
    return AccountService(c).resubscribe(ctx)


# ---- comunidad (publico) --------------------------------------------------
@router.get("/profiles")
def profiles(q: str = "", kind: str = "", c=Depends(get_container)):
    return {"items": ProfileService(c).search(q, kind)}


@router.get("/profiles/{uid}")
def profile(uid: str, c=Depends(get_container)):
    return ProfileService(c).detail(uid)


@router.get("/follows")
def following(c=Depends(get_container), ctx: AuthContext = Depends(authenticated)):
    return {"items": FollowService(c).following(ctx)}


@router.post("/follows/{uid}", status_code=201)
def follow(uid: str, c=Depends(get_container), ctx: AuthContext = Depends(authenticated)):
    return FollowService(c).follow(ctx, uid)


@router.delete("/follows/{uid}", status_code=204)
def unfollow(uid: str, c=Depends(get_container), ctx: AuthContext = Depends(authenticated)):
    FollowService(c).unfollow(ctx, uid)
    return Response(status_code=204)


# ---- resenas ----------------------------------------------------------------
@router.post("/reviews", status_code=201)
def create_review(body: ReviewIn, c=Depends(get_container), ctx: AuthContext = Depends(require(CLIENT))):
    return ReviewService(c).create(ctx, body)


@router.get("/reviews")
def list_reviews(target_id: str = Query(min_length=1), c=Depends(get_container)):
    return ReviewService(c).list(target_id)


# ---- medios y tasas ---------------------------------------------------------
@router.post("/media/upload-url")
def upload_url(body: UploadIn, c=Depends(get_container), ctx: AuthContext = Depends(authenticated)):
    return MediaService(c).upload_url(ctx, body.content_type, body.size)


@router.get("/fx/latest")
def fx_latest(c=Depends(get_container), ctx: AuthContext = Depends(authenticated)):
    latest = c.fx.latest()
    if not latest:  # la ausencia de tasas no es un error: la equivalencia sera nula
        return {"available": False, "base": "USD", "date": None, "rates": {}}
    return {"available": True, "base": latest["base"], "date": latest["date"], "rates": latest["rates"]}


# ---- contabilidad (compartida por los tres tipos de empresa) --------------------
@router.get("/ledger")
def ledger(since: str | None = None, until: str | None = None, type: str | None = None,
           c=Depends(get_container), ctx: AuthContext = Depends(company)):
    base = company_of(c, ctx).get("base_currency", "COP")
    entries = c.accounting.list(ctx.company_id, since, until, type)
    return {"base_currency": base, "summary": c.accounting.summary(entries, base), "entries": entries}


@router.post("/ledger", status_code=201)
def ledger_manual(body: LedgerManualIn, c=Depends(get_container), ctx: AuthContext = Depends(company)):
    base = company_of(c, ctx).get("base_currency", "COP")
    entry = c.accounting.manual(ctx.company_id, base, body.kind, body.amount, body.currency, body.note)
    c.audit.log(ctx.company_id, ctx.user_id, "LEDGER_MANUAL", {"type": entry["type"], "id": entry["id"]})
    return entry


@router.get("/ledger/export")
def ledger_export(since: str | None = None, until: str | None = None,
                  c=Depends(get_container), ctx: AuthContext = Depends(company)):
    csv_text = c.accounting.export_csv(c.accounting.list(ctx.company_id, since, until))
    return Response(csv_text.encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="libro-contable.csv"'})


# ---- administradores de empresa (solo propietario) -------------------------------
@router.post("/company/admins", status_code=201)
def create_admin(body: AdminIn, c=Depends(get_container), ctx: AuthContext = Depends(require(OWNER))):
    return CompanyAdminService(c).create(ctx, body)


@router.get("/company/admins")
def list_admins(c=Depends(get_container), ctx: AuthContext = Depends(require(OWNER))):
    return {"items": CompanyAdminService(c).list(ctx)}


@router.patch("/company/admins/{admin_id}")
def patch_admin(admin_id: str, body: AdminPatch, c=Depends(get_container),
                ctx: AuthContext = Depends(require(OWNER))):
    return CompanyAdminService(c).set_active(ctx, admin_id, body.active)


# ---- auditoria ----------------------------------------------------------------------
@router.get("/audit")
def audit(action: str | None = None, actor_id: str | None = None, since: str | None = None,
          until: str | None = None, order: str = "desc", c=Depends(get_container),
          ctx: AuthContext = Depends(require(OWNER))):
    return {"items": c.audit.by_company(ctx.company_id, action=action, actor_id=actor_id, since=since,
                                        until=until, newest_first=order != "asc")}


@router.get("/audit/me")
def audit_me(c=Depends(get_container), ctx: AuthContext = Depends(authenticated)):
    if not ctx.role:
        raise NotFoundError("Completa tu perfil primero")
    return {"items": c.audit.by_actor(ctx.user_id)}
