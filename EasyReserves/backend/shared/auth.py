"""AuthContext: identidad y rol salen SIEMPRE del token. Los servicios nunca confian en ids del cuerpo."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

from .errors import ForbiddenError, UnauthenticatedError

CLIENT, OWNER, ADMIN, PLATFORM = "CLIENT", "COMPANY_OWNER", "COMPANY_ADMIN", "PLATFORM_ADMIN"
COMPANY_ROLES = (OWNER, ADMIN)
_PRIORITY = (PLATFORM, OWNER, ADMIN, CLIENT)
COMPANY_TYPES = ("EVENTS", "LODGING", "TRANSPORT")


@dataclass(frozen=True)
class AuthContext:
    user_id: str
    role: str | None
    email: str = ""
    company_id: str | None = None
    company_type: str | None = None
    groups: tuple = ()

    @property
    def is_company(self) -> bool:
        return self.role in COMPANY_ROLES

    @property
    def is_client(self) -> bool:
        return self.role == CLIENT


def parse_groups(raw) -> tuple:
    if isinstance(raw, (list, tuple)):
        return tuple(str(g) for g in raw)
    text = str(raw or "").strip().strip("[]")
    return tuple(g for g in re.split(r"[,\s]+", text) if g)


def pick_role(groups) -> str | None:
    return next((r for r in _PRIORITY if r in groups), None)


def local_mode() -> bool:
    return os.environ.get("AUTH_MODE") == "local"


def assert_safe_mode() -> None:
    """La autenticacion simulada nunca debe arrancar dentro de AWS."""
    if local_mode() and os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
        raise RuntimeError("AUTH_MODE=local no esta permitido dentro de AWS Lambda")


def context_from_request(request) -> AuthContext:
    if local_mode():
        h = request.headers
        user = h.get("x-test-user")
        if not user:
            raise UnauthenticatedError("Falta el token")
        groups = parse_groups(h.get("x-test-groups", ""))
        role = pick_role(groups)
        company_id = h.get("x-test-company-id") or (user if role == OWNER else None)
        return AuthContext(user, role, h.get("x-test-email", ""), company_id,
                           h.get("x-test-company-type") or None, groups)
    event = request.scope.get("aws.event") or {}
    claims = (((event.get("requestContext") or {}).get("authorizer") or {}).get("jwt") or {}).get("claims") or {}
    sub = claims.get("sub")
    if not sub:
        raise UnauthenticatedError("Token ausente o invalido")
    groups = parse_groups(claims.get("cognito:groups", ""))
    role = pick_role(groups)
    company_id = claims.get("custom:company_id") or None
    return AuthContext(sub, role, claims.get("email", ""), company_id,
                       claims.get("custom:company_type") or None, groups)


def check_roles(ctx: AuthContext, roles: tuple, company_type: str | None = None) -> None:
    if roles and ctx.role not in roles:
        raise ForbiddenError("No tienes permiso para esta accion")
    if company_type and ctx.company_type != company_type:
        raise ForbiddenError("Esta accion no corresponde al tipo de tu empresa")
    if ctx.is_company and not ctx.company_id:
        raise ForbiddenError("La cuenta de empresa no esta completa")
