"""Rutas comunes a hospedaje y transporte: vinculaciones recibidas, solicitudes y panel."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from .auth import AuthContext
from .deps import get_container, require
from .links import LinkService
from .service_requests import ServiceRequestService


def provider_router(service: str, kind: str) -> tuple[APIRouter, object]:
    router = APIRouter(prefix=f"/{service}")
    provider = require("COMPANY_OWNER", "COMPANY_ADMIN", company_type=kind)

    @router.get("/links")
    def links(status: str | None = None, c=Depends(get_container), ctx: AuthContext = Depends(provider)):
        return {"items": LinkService(c).inbox(ctx, kind, status)}

    @router.post("/links/{link_id:path}/accept")
    def accept_link(link_id: str, c=Depends(get_container), ctx: AuthContext = Depends(provider)):
        return LinkService(c).decide(ctx, link_id, True, kind)

    @router.post("/links/{link_id:path}/reject")
    def reject_link(link_id: str, c=Depends(get_container), ctx: AuthContext = Depends(provider)):
        return LinkService(c).decide(ctx, link_id, False, kind)

    @router.get("/requests")
    def requests(status: str | None = None, c=Depends(get_container), ctx: AuthContext = Depends(provider)):
        return {"items": ServiceRequestService(c).inbox(ctx, kind, status)}

    @router.post("/requests/{request_id}/accept")
    def accept_request(request_id: str, c=Depends(get_container), ctx: AuthContext = Depends(provider)):
        return ServiceRequestService(c).decide(ctx, request_id, True, kind)

    @router.post("/requests/{request_id}/reject")
    def reject_request(request_id: str, c=Depends(get_container), ctx: AuthContext = Depends(provider)):
        return ServiceRequestService(c).decide(ctx, request_id, False, kind)

    @router.get("/dashboard")
    def dashboard(c=Depends(get_container), ctx: AuthContext = Depends(provider)):
        return ServiceRequestService(c).dashboard(ctx, kind)

    return router, provider
