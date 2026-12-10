"""Arranque local para desarrollo y pruebas E2E: backend completo sobre moto + frontend estatico.

    python local.py            # http://127.0.0.1:8000
AUTH_MODE=local: no usa Cognito real. NUNCA se ejecuta dentro de AWS (la Lambda se niega a arrancar).
"""
from __future__ import annotations

import base64
import json
import os
import sys
import uuid
from pathlib import Path

os.environ.setdefault("AUTH_MODE", "local")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "test")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "test")
os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")

ROOT = Path(__file__).resolve().parent
FRONTEND = ROOT.parent / "frontend"
SERVICES = ("core", "client", "events", "lodging", "transport")
CONFIRM_CODE = "123456"


def build_gateway(resources: dict):
    import importlib

    from shared.container import ServiceContainer

    idp = resources["clients"]["cognito-idp"]
    pool = resources["pool"]
    apps = {}
    for name in SERVICES:
        mod = importlib.import_module(f"{name}.app")
        apps[name] = mod.build_app(ServiceContainer(name, env=resources["env"], clients=resources["clients"]))
    users: dict[str, dict] = {}  # correo -> {sub, password, confirmed}

    def claims_headers(sub: str) -> list[tuple[bytes, bytes]]:
        """Reproduce lo que haria el authorizer JWT: grupos y atributos de la cuenta."""
        groups = [g["GroupName"] for g in idp.admin_list_groups_for_user(UserPoolId=pool, Username=sub)["Groups"]]
        attrs = {a["Name"]: a["Value"] for a in idp.admin_get_user(UserPoolId=pool, Username=sub)["UserAttributes"]}
        pairs = {"x-test-user": sub, "x-test-groups": ",".join(groups), "x-test-email": attrs.get("email", ""),
                 "x-test-company-id": attrs.get("custom:company_id", ""),
                 "x-test-company-type": attrs.get("custom:company_type", "")}
        return [(k.encode(), v.encode()) for k, v in pairs.items() if v]

    async def json_response(send, status, body):
        raw = json.dumps(body).encode()
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(raw)).encode())]})
        await send({"type": "http.response.body", "body": raw})

    async def read_body(receive) -> bytes:
        body = b""
        while True:
            msg = await receive()
            body += msg.get("body", b"")
            if not msg.get("more_body"):
                return body

    async def local_auth(scope, receive, send):
        action = scope["path"].rsplit("/", 1)[-1]
        data = json.loads((await read_body(receive)) or b"{}")
        email = (data.get("email") or "").strip().lower()
        if action == "signup":
            if email in users:
                return await json_response(send, 409, {"error": {"code": "EMAIL_EXISTS", "message": "El correo ya esta registrado"}})
            if len(data.get("password", "")) < 10:
                return await json_response(send, 422, {"error": {"code": "VALIDATION_ERROR", "message": "La contrasena debe tener al menos 10 caracteres"}})
            sub = str(uuid.uuid4())
            idp.admin_create_user(UserPoolId=pool, Username=sub, MessageAction="SUPPRESS", UserAttributes=[
                {"Name": "email", "Value": email}, {"Name": "email_verified", "Value": "true"}])
            users[email] = {"sub": sub, "password": data["password"], "confirmed": False}
            return await json_response(send, 200, {"needs_confirmation": True, "hint": f"Codigo local: {CONFIRM_CODE}"})
        user = users.get(email)
        if action == "confirm" and user and data.get("code") == CONFIRM_CODE:
            user["confirmed"] = True
            return await json_response(send, 200, {"confirmed": True})
        if action in ("login", "refresh"):
            if action == "refresh":
                sub = (data.get("refresh_token") or "").removeprefix("local-refresh:")
                user = next((u for u in users.values() if u["sub"] == sub), None)
            elif user and user["password"] != data.get("password"):
                user = None
            if user and user["confirmed"]:
                return await json_response(send, 200, {"id_token": f"local:{user['sub']}",
                                                       "refresh_token": f"local-refresh:{user['sub']}", "expires_in": 3600})
            return await json_response(send, 401, {"error": {"code": "UNAUTHENTICATED", "message": "Credenciales invalidas o cuenta sin confirmar"}})
        if action == "forgot":
            return await json_response(send, 200, {"hint": f"Codigo local: {CONFIRM_CODE}"})
        if action == "reset" and user and data.get("code") == CONFIRM_CODE:
            user["password"] = data.get("password", user["password"])
            return await json_response(send, 200, {"reset": True})
        return await json_response(send, 400, {"error": {"code": "BAD_REQUEST", "message": "Solicitud no valida"}})

    from starlette.staticfiles import StaticFiles
    static = StaticFiles(directory=str(FRONTEND), html=True) if FRONTEND.exists() else None

    async def gateway(scope, receive, send):
        if scope["type"] != "http":
            return
        path = scope["path"]
        first = path.strip("/").split("/")[0]
        if path == "/config.js":
            cfg = {"mode": "local", "apiUrl": "", "region": "us-east-1", "userPoolId": "", "clientId": "",
                   "mediaBase": "/medios"}
            raw = f"window.ER_CONFIG = {json.dumps(cfg)};".encode()
            await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"text/javascript")]})
            return await send({"type": "http.response.body", "body": raw})
        if first == "local-auth":
            return await local_auth(scope, receive, send)
        if first in apps:
            headers = [(k, v) for k, v in scope["headers"] if not k.startswith(b"x-test-")]
            auth = dict(scope["headers"]).get(b"authorization", b"").decode()
            if auth.startswith("Bearer local:"):
                try:
                    headers += claims_headers(auth.removeprefix("Bearer local:"))
                except Exception:
                    return await json_response(send, 401, {"error": {"code": "UNAUTHENTICATED", "message": "Token invalido"}})
            return await apps[first]({**scope, "headers": headers}, receive, send)
        if static:
            return await static(scope, receive, send)
        return await json_response(send, 404, {"error": {"code": "NOT_FOUND", "message": "No encontrado"}})

    return gateway


def seed(resources: dict) -> None:
    from shared.container import ServiceContainer
    ServiceContainer("core", env=resources["env"], clients=resources["clients"]).repo("fx_rates").put({
        "base": "USD", "date": "2026-12-08", "source": "local",
        "rates": {"COP": "4000", "EUR": "0.9", "MXN": "18", "USD": "1"}})


def main() -> None:
    import uvicorn
    from moto import mock_aws

    from local_env import create_resources
    port = int(os.environ.get("PORT", "8000"))
    with mock_aws():
        resources = create_resources()
        seed(resources)
        print(f"EasyReserves local en http://127.0.0.1:{port}  (codigo de confirmacion: {CONFIRM_CODE})")
        uvicorn.run(build_gateway(resources), host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    main()
