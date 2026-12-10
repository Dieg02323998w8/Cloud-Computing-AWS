"""Dependencias de FastAPI: contenedor, contexto de autenticacion y control de roles."""
from __future__ import annotations

from fastapi import Depends, Request

from .app_factory import user_id_var
from .auth import ADMIN, AuthContext, check_roles, context_from_request
from .container import ServiceContainer
from .errors import ForbiddenError


def get_container(request: Request) -> ServiceContainer:
    return request.app.state.container


def get_ctx(request: Request) -> AuthContext:
    return context_from_request(request)


def authenticated(request: Request, c: ServiceContainer = Depends(get_container)) -> AuthContext:
    ctx = context_from_request(request)
    user_id_var.set(ctx.user_id)
    if ctx.role == ADMIN:  # un administrador desactivado pierde acceso aunque su token siga vigente
        user = c.repo("users").get(ctx.user_id)
        if not user or user.get("active") is False:
            raise ForbiddenError("Cuenta desactivada")
    return ctx


def require(*roles: str, company_type: str | None = None):
    def dep(request: Request, c: ServiceContainer = Depends(get_container)) -> AuthContext:
        ctx = authenticated(request, c)
        check_roles(ctx, roles, company_type)
        return ctx
    return dep
