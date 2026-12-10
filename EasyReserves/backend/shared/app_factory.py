"""Fabrica de aplicaciones FastAPI: manejo de errores, correlacion y adaptador Mangum."""
from __future__ import annotations

import json
import time
from contextvars import ContextVar
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from mangum import Mangum

from .auth import assert_safe_mode, local_mode
from .container import ServiceContainer
from .errors import DomainError
from .repository import AccessDenied

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")
user_id_var: ContextVar[str] = ContextVar("user_id", default="-")
_SERVICE = {"name": "-"}


def log(level: str, message: str, **extra) -> None:
    """Una linea JSON por stdout (sin prefijos): la leen los filtros de metricas y CloudWatch Logs Insights."""
    print(json.dumps({"level": level, "message": message, "service": _SERVICE["name"], "request_id": request_id_var.get(),
                      "user": user_id_var.get(), **extra}, default=str), flush=True)


def error_body(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message, "request_id": request_id_var.get()}}


def create_app(service: str, routers: list, container: ServiceContainer | None = None) -> FastAPI:
    assert_safe_mode()
    _SERVICE["name"] = service
    app = FastAPI(title=f"EasyReserves {service}", docs_url="/docs" if local_mode() else None,
                  redoc_url=None, openapi_url=None if not local_mode() else "/openapi.json")
    app.state.container = container or ServiceContainer(service)
    app.state.service = service

    @app.middleware("http")
    async def correlation(request: Request, call_next):
        ctx = request.scope.get("aws.context")
        rid = getattr(ctx, "aws_request_id", None) or request.headers.get("x-request-id") or uuid4().hex
        request_id_var.set(rid)
        started = time.time()
        response = await call_next(request)
        response.headers["x-request-id"] = rid
        log("INFO", "request", method=request.method, path=request.url.path,
            status=response.status_code, ms=int((time.time() - started) * 1000))
        return response

    @app.exception_handler(DomainError)
    async def domain_handler(_: Request, exc: DomainError):
        return JSONResponse(error_body(exc.code, exc.message), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(_: Request, exc: RequestValidationError):
        errors = exc.errors()
        if any(e.get("type") == "json_invalid" for e in errors):
            return JSONResponse(error_body("BAD_REQUEST", "JSON mal formado"), status_code=400)
        first = errors[0] if errors else {}
        loc = ".".join(str(p) for p in first.get("loc", []) if p not in ("body", "query"))
        msg = first.get("msg", "Datos no validos")
        msg = msg.replace("Value error, ", "")
        return JSONResponse(error_body("VALIDATION_ERROR", f"{loc}: {msg}" if loc else msg), status_code=422)

    @app.exception_handler(AccessDenied)
    async def denied_handler(_: Request, exc: AccessDenied):
        app.state.container.metrics.count("InternalErrors")
        log("ERROR", "acceso denegado interno", detail=str(exc))
        return JSONResponse(error_body("INTERNAL_ERROR", "Error interno"), status_code=500)

    @app.exception_handler(Exception)
    async def unexpected(_: Request, exc: Exception):
        app.state.container.metrics.count("InternalErrors")
        log("ERROR", "error inesperado", detail=repr(exc))
        return JSONResponse(error_body("INTERNAL_ERROR", "Error interno"), status_code=500)

    @app.get(f"/{service}/health")
    def health():
        return {"status": "ok", "service": service}

    for router in routers:
        app.include_router(router)
    return app


def make_handler(app: FastAPI):
    return Mangum(app, lifespan="off")
