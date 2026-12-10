from __future__ import annotations

import re

from shared.auth import ADMIN, CLIENT, COMPANY_TYPES, OWNER, PLATFORM, AuthContext
from shared.errors import (DuplicateError, EmailExistsError, ForbiddenError, NotFoundError,
                           ValidationError)
from shared.text import city_zone_key, now_iso
from shared.vault import DOC_TYPES


class AccountService:
    def __init__(self, container):
        self.c = container

    @property
    def pool(self) -> str:
        return self.c.setting("USER_POOL_ID")

    # ---- alta de cuenta (flujo F1) ---------------------------------------
    def create(self, ctx: AuthContext, body) -> dict:
        c = self.c
        role = body.role.upper()
        if role in (PLATFORM, ADMIN):
            raise ForbiddenError("Ese rol no se puede asignar desde la aplicacion")
        if role not in (CLIENT, OWNER):
            raise ValidationError("El rol debe ser CLIENT o COMPANY_OWNER")
        email = (ctx.email or "").strip().lower()
        if not email:
            raise ValidationError("El token no incluye un correo")
        if c.repo("users").get(ctx.user_id):
            raise DuplicateError("La cuenta ya esta completa")
        if c.repo("users").by_email(email):
            raise EmailExistsError("El correo ya esta registrado")
        item = {"id": ctx.user_id, "email": email, "name": body.name.strip(), "role": role,
                "country": body.country.strip(), "region": (body.region or "").strip() or None, "city": body.city.strip(), "zone": (body.zone or "").strip() or None,
                "address": body.address, "phone": body.phone, "bio": body.bio or "", "show_activity": False,
                "active": True, "created_at": now_iso(),
                "base_currency": (body.base_currency or "COP").upper()}
        if role == OWNER:
            ctype = (body.company_type or "").upper()
            if ctype not in COMPANY_TYPES:
                raise ValidationError("El tipo de empresa debe ser EVENTS, LODGING o TRANSPORT")
            if not (body.owner_name or "").strip():
                raise ValidationError("El nombre del propietario es obligatorio")
            if not re.fullmatch(r"[\w.\-]{5,30}", (body.nit or "").strip()):
                raise ValidationError("El NIT no es valido")
            if not item["zone"]:
                raise ValidationError("La zona es obligatoria para las empresas")
            item.update(company_type=ctype, company_id=ctx.user_id, owner_name=body.owner_name.strip(),
                        nit=body.nit.strip())
        item["city_zone"] = city_zone_key(item["country"], item["city"], item["zone"] or "") if role == OWNER else None
        cognito = c.client("cognito-idp")
        cognito.admin_add_user_to_group(UserPoolId=self.pool, Username=ctx.user_id, GroupName=role)
        if role == OWNER:  # solo el backend fija estos atributos; el usuario no puede escribirlos
            cognito.admin_update_user_attributes(UserPoolId=self.pool, Username=ctx.user_id, UserAttributes=[
                {"Name": "custom:company_id", "Value": ctx.user_id},
                {"Name": "custom:company_type", "Value": item["company_type"]}])
        c.repo("users").put_new(item)
        subscribed = True
        try:
            c.subscriptions.subscribe(email, ctx.user_id)
        except Exception:
            subscribed = False
            c.metrics.count("NotificationFailures")
        c.audit.log(item.get("company_id") or ctx.user_id, ctx.user_id, "ACCOUNT_CREATED", {"role": role})
        return {**self._private(item), "notifications": {"subscribed": subscribed, "confirmed": False},
                "refresh_token_required": True}

    # ---- perfil propio -----------------------------------------------------
    def me(self, ctx: AuthContext) -> dict:
        user = self.c.repo("users").get(ctx.user_id)
        if not user:
            raise NotFoundError("Completa tu perfil primero")
        out = self._private(user)
        doc = self.c.vault.get(ctx.user_id) if user["role"] == CLIENT else None
        if doc:
            out["document"] = doc
        return out

    def update(self, ctx: AuthContext, body) -> dict:
        c = self.c
        user = c.repo("users").get(ctx.user_id)
        if not user:
            raise NotFoundError("Completa tu perfil primero")
        data = body.model_dump(exclude_none=True)
        doc_type, doc_number = data.pop("document_type", None), data.pop("document_number", None)
        new_email = data.pop("email", None)
        if user["role"] == ADMIN:
            data = {k: v for k, v in data.items() if k in ("name",)}
        user = {**user, **data}
        if user["role"] == OWNER:
            user["city_zone"] = city_zone_key(user["country"], user["city"], user.get("zone") or "")
            if not user.get("zone"):
                raise ValidationError("La zona es obligatoria para las empresas")
        if new_email and new_email.strip().lower() != user["email"]:
            new_email = new_email.strip().lower()
            if c.repo("users").by_email(new_email):
                raise EmailExistsError("El correo ya esta registrado")
            old = user["email"]
            c.client("cognito-idp").admin_update_user_attributes(
                UserPoolId=self.pool, Username=ctx.user_id,
                UserAttributes=[{"Name": "email", "Value": new_email}, {"Name": "email_verified", "Value": "true"}])
            user["email"] = new_email
            c.subscriptions.change_email(old, new_email, ctx.user_id)  # baja del anterior y alta del nuevo
        c.repo("users").put(user)
        if doc_type or doc_number:
            if user["role"] != CLIENT:
                raise ValidationError("Solo los clientes guardan documento personal")
            if not (doc_type and doc_number):
                raise ValidationError("Indica tipo y numero de documento")
            c.vault.put(ctx.user_id, doc_type, doc_number)
        c.audit.log(user.get("company_id") or ctx.user_id, ctx.user_id, "PROFILE_UPDATED",
                    {"fields": sorted(list(data) + (["email"] if new_email else []))})
        return self.me(ctx)

    # ---- notificaciones ----------------------------------------------------
    def notification_status(self, ctx: AuthContext) -> dict:
        user = self._need(ctx)
        return self.c.subscriptions.status(user["email"], ctx.user_id)

    def resubscribe(self, ctx: AuthContext) -> dict:
        user = self._need(ctx)
        self.c.subscriptions.resubscribe(user["email"], ctx.user_id)
        return {"sent": True, **self.c.subscriptions.status(user["email"], ctx.user_id)}

    def _need(self, ctx: AuthContext) -> dict:
        user = self.c.repo("users").get(ctx.user_id)
        if not user:
            raise NotFoundError("Completa tu perfil primero")
        return user

    @staticmethod
    def _private(user: dict) -> dict:
        return {k: v for k, v in user.items() if k not in ("city_zone",)}
