from __future__ import annotations

from shared.auth import ADMIN, AuthContext
from shared.errors import EmailExistsError, NotFoundError
from shared.text import now_iso


class CompanyAdminService:
    """Administradores de empresa: los crea y desactiva solo el propietario; cada uno usa su propio acceso."""

    def __init__(self, container):
        self.c = container

    @property
    def pool(self) -> str:
        return self.c.setting("USER_POOL_ID")

    def create(self, ctx: AuthContext, body) -> dict:
        c = self.c
        owner = c.repo("users").get(ctx.company_id)
        if c.repo("users").by_email(body.email):
            raise EmailExistsError("El correo ya esta registrado")
        cognito = c.client("cognito-idp")
        try:
            resp = cognito.admin_create_user(
                UserPoolId=self.pool, Username=body.email, MessageAction="SUPPRESS", UserAttributes=[
                    {"Name": "email", "Value": body.email}, {"Name": "email_verified", "Value": "true"},
                    {"Name": "custom:company_id", "Value": ctx.company_id},
                    {"Name": "custom:company_type", "Value": owner["company_type"]}])
        except cognito.exceptions.UsernameExistsException as exc:
            raise EmailExistsError("El correo ya esta registrado") from exc
        username = resp["User"]["Username"]
        attrs = {a["Name"]: a["Value"] for a in resp["User"].get("Attributes", [])}
        sub = attrs.get("sub", username)
        cognito.admin_set_user_password(UserPoolId=self.pool, Username=username, Password=body.password,
                                        Permanent=True)
        cognito.admin_add_user_to_group(UserPoolId=self.pool, Username=username, GroupName=ADMIN)
        item = {"id": sub, "cognito_username": username, "email": body.email, "name": body.name.strip(),
                "role": ADMIN, "company_id": ctx.company_id, "company_type": owner["company_type"],
                "owner_id": ctx.user_id, "active": True, "created_at": now_iso(),
                "base_currency": owner.get("base_currency")}
        c.repo("users").put_new(item)
        if body.subscribe_notifications:
            c.subscriptions.subscribe(body.email, ctx.company_id)  # recibe los avisos de la empresa
        c.audit.log(ctx.company_id, ctx.user_id, "ADMIN_CREATED", {"admin_id": sub})
        return self._public(item)

    def list(self, ctx: AuthContext) -> list[dict]:
        return [self._public(u) for u in self.c.repo("users").admins_of(ctx.company_id)]

    def set_active(self, ctx: AuthContext, admin_id: str, active: bool) -> dict:
        c = self.c
        admin = c.repo("users").get(admin_id)
        if not admin or admin.get("role") != ADMIN or admin.get("company_id") != ctx.company_id:
            raise NotFoundError("Administrador no encontrado")
        cognito = c.client("cognito-idp")
        username = admin.get("cognito_username", admin["email"])
        if active:
            cognito.admin_enable_user(UserPoolId=self.pool, Username=username)
        else:
            cognito.admin_disable_user(UserPoolId=self.pool, Username=username)
            cognito.admin_user_global_sign_out(UserPoolId=self.pool, Username=username)
        admin = c.repo("users").update(admin_id, expr="SET active = :a", values={":a": active})
        c.audit.log(ctx.company_id, ctx.user_id, "ADMIN_ENABLED" if active else "ADMIN_DISABLED",
                    {"admin_id": admin_id})
        return self._public(admin)

    @staticmethod
    def _public(u: dict) -> dict:
        return {"id": u["id"], "email": u["email"], "name": u["name"], "active": u.get("active", True),
                "created_at": u.get("created_at")}
