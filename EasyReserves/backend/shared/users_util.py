"""Utilidades sobre cuentas compartidas por varios servicios."""
from __future__ import annotations

from .auth import AuthContext
from .errors import ForbiddenError, NotFoundError


def company_of(c, ctx: AuthContext) -> dict:
    """Registro de la empresa (propietario) sobre la que actua el usuario."""
    company = c.repo("users").get(ctx.company_id)
    if not company:
        raise NotFoundError("Empresa no encontrada")
    return company


def base_currency(company: dict) -> str:
    return company.get("base_currency") or "COP"


def public_profile(u: dict) -> dict:
    """Perfil publico: nunca incluye correo, documento, telefono ni direccion."""
    kind = u.get("company_type") or ("CLIENT" if u.get("role") == "CLIENT" else None)
    return {"id": u["id"], "name": u.get("name"), "kind": kind, "role": u.get("role"),
            "bio": u.get("bio", ""), "avatar_key": u.get("avatar_key"), "country": u.get("country"),
            "city": u.get("city"), "zone": u.get("zone"), "show_activity": bool(u.get("show_activity"))}


def require_owner_of(ctx: AuthContext, company_id: str) -> None:
    if ctx.company_id != company_id:
        raise ForbiddenError("El recurso pertenece a otra empresa")
