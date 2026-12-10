"""Entorno de pruebas: moto + las 16 tablas creadas desde shared/tables.json (la misma fuente que Terraform)."""
from __future__ import annotations

import importlib
import json
import os
from datetime import datetime, timedelta, timezone

import boto3
import pytest
from fastapi.testclient import TestClient
from moto import mock_aws

from local_env import PREFIX, create_resources
from shared.container import PERMISSIONS, TABLES, ServiceContainer

SERVICES = ("core", "client", "events", "lodging", "transport")


def future(days=10, hours=0):
    return (datetime.now(timezone.utc) + timedelta(days=days, hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")


def H(user, groups="", email=None, company_id=None, company_type=None):
    h = {"x-test-user": user, "x-test-groups": groups, "x-test-email": email or f"{user}@mail.test"}
    if company_id:
        h["x-test-company-id"] = company_id
    if company_type:
        h["x-test-company-type"] = company_type
    return h


class World:
    def __init__(self):
        self.region = "us-east-1"
        self.published: list[dict] = []
        res = create_resources(self.region)
        self.clients, self.env = res["clients"], res["env"]
        self.topic, self.pool, self.key = res["topic"], res["pool"], res["key"]
        self.clients["sns"].meta.events.register("provide-client-params.sns.Publish", self._spy)
        self._apps: dict[str, TestClient] = {}
        self.seed_fx({"COP": "4000", "EUR": "0.9", "MXN": "18"})

    def _spy(self, params, **kw):
        attrs = {k: v["StringValue"] for k, v in params.get("MessageAttributes", {}).items()}
        self.published.append({"subject": params.get("Subject"), "message": params.get("Message"), **attrs})

    # ---- construccion de servicios ----------------------------------------
    def container(self, service: str) -> ServiceContainer:
        return ServiceContainer(service, env=self.env, clients=self.clients)

    def api(self, service: str) -> TestClient:
        if service not in self._apps:
            mod = importlib.import_module(f"{service}.app")
            self._apps[service] = TestClient(mod.build_app(self.container(service)), raise_server_exceptions=False)
        return self._apps[service]

    def repo(self, table: str):
        """Repositorio con permisos totales (solo para sembrar y comprobar estado en pruebas)."""
        from shared.repositories import REPO_CLASSES
        from shared.repository import DynamoRepository
        cls = REPO_CLASSES.get(table, DynamoRepository)
        return cls(self.clients["dynamodb"], PREFIX + table, TABLES[table], mode="RW", scan=True, name=table)

    # ---- datos ---------------------------------------------------------------
    def seed_fx(self, rates: dict, date="2026-12-06"):
        self.repo("fx_rates").put({"base": "USD", "date": date, "rates": rates, "source": "test"})

    def cognito_user(self, sub, email):
        self.clients["cognito-idp"].admin_create_user(
            UserPoolId=self.pool, Username=sub, MessageAction="SUPPRESS",
            UserAttributes=[{"Name": "email", "Value": email}, {"Name": "email_verified", "Value": "true"}])

    def signup(self, sub, role, **extra):
        """Flujo F1: usuario en Cognito + POST /core/accounts. Devuelve (headers, respuesta)."""
        email = extra.pop("email", f"{sub}@mail.test")
        self.cognito_user(sub, email)
        body = {"role": role, "name": extra.pop("name", sub.title()), "country": "Colombia", "city": "Cali",
                "zone": extra.pop("zone", "Pance"), "base_currency": extra.pop("base_currency", "COP")}
        if role == "COMPANY_OWNER":
            body.update(company_type=extra.pop("company_type", "EVENTS"), owner_name="Dueno", nit="900123456")
        body.update(extra)
        h = H(sub, role, email, company_id=sub if role == "COMPANY_OWNER" else None,
              company_type=body.get("company_type"))
        r = self.api("core").post("/core/accounts", json=body, headers=h)
        assert r.status_code == 201, r.text
        return h, r.json()

    def organizer(self, sub="org1", **kw):
        return self.signup(sub, "COMPANY_OWNER", company_type="EVENTS", **kw)[0]

    def lodging(self, sub="hotel1", **kw):
        return self.signup(sub, "COMPANY_OWNER", company_type="LODGING", **kw)[0]

    def transport(self, sub="bus1", **kw):
        return self.signup(sub, "COMPANY_OWNER", company_type="TRANSPORT", **kw)[0]

    def customer(self, sub="cli1", **kw):
        return self.signup(sub, "CLIENT", **kw)[0]

    def event(self, headers, **over):
        body = {"title": "Tour al Pacifico", "category": "Aventura", "date": future(), "country": "Colombia",
                "city": "Cali", "zone": "Pance", "location": "Muelle", "price": "100000", "currency": "COP",
                "capacity": 10, "description": "Salida"}
        body.update(over)
        r = self.api("events").post("/events", json=body, headers=headers)
        assert r.status_code == 201, r.text
        return r.json()

    def book(self, headers, event_id, quantity=1, kind="INDIVIDUAL", key=None, **extra):
        h = dict(headers)
        h["Idempotency-Key"] = key or os.urandom(6).hex()
        return self.api("client").post("/client/bookings", json={
            "event_id": event_id, "quantity": quantity, "kind": kind, **extra}, headers=h)

    def sent_to(self, recipient):
        return [m for m in self.published if m.get("recipient_id") == recipient]


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("AUTH_MODE", "local")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME", raising=False)


@pytest.fixture
def world():
    with mock_aws():
        yield World()
