"""ServiceContainer: construye repositorios y servicios. En pruebas se inyectan clientes de moto."""
from __future__ import annotations

import json
import os
from functools import cached_property
from pathlib import Path

import boto3

from .repository import DynamoRepository, transact

_HERE = Path(__file__).parent
TABLES: dict = json.loads((_HERE / "tables.json").read_text(encoding="utf-8"))
PERMISSIONS: dict = json.loads((_HERE / "permissions.json").read_text(encoding="utf-8"))


class ServiceContainer:
    def __init__(self, service: str, env: dict | None = None, clients: dict | None = None):
        self.service = service
        self.env = dict(os.environ if env is None else env)
        self._clients = dict(clients or {})
        self._repos: dict[str, DynamoRepository] = {}

    # ---- configuracion -----------------------------------------------------
    def setting(self, key: str, default: str = "") -> str:
        return self.env.get(key, default)

    @property
    def region(self) -> str:
        return self.env.get("AWS_REGION") or self.env.get("AWS_DEFAULT_REGION") or "us-east-1"

    def client(self, name: str):
        if name not in self._clients:
            self._clients[name] = boto3.client(name, region_name=self.region)
        return self._clients[name]

    # ---- datos -------------------------------------------------------------
    def repo(self, table: str) -> DynamoRepository:
        if table not in self._repos:
            grant = PERMISSIONS["tables"].get(table, {}).get(self.service)
            if not grant:
                from .repository import AccessDenied
                raise AccessDenied(f"{self.service} no tiene acceso a {table}")
            scan = table in PERMISSIONS.get("scan", {}).get(self.service, [])
            prefix = self.setting("TABLE_PREFIX", "er-test-")
            from .repositories import REPO_CLASSES
            cls = REPO_CLASSES.get(table, DynamoRepository)
            self._repos[table] = cls(self.client("dynamodb"), prefix + table, TABLES[table],
                                     mode=grant, scan=scan, name=table)
        return self._repos[table]

    def transact(self, ops: list[dict]) -> None:
        transact(self.client("dynamodb"), ops)

    # ---- servicios compartidos (construccion perezosa) ---------------------
    @cached_property
    def fx(self):
        from .fx import FxService
        return FxService(self)

    @cached_property
    def pricing(self):
        from .pricing import PricingService
        return PricingService()

    @cached_property
    def accounting(self):
        from .accounting import AccountingService
        return AccountingService(self)

    @cached_property
    def notifier(self):
        from .notifications import NotificationService
        return NotificationService(self)

    @cached_property
    def subscriptions(self):
        from .notifications import SubscriptionService
        return SubscriptionService(self)

    @cached_property
    def audit(self):
        from .audit import AuditService
        return AuditService(self)

    @cached_property
    def vault(self):
        from .vault import DocumentVault
        return DocumentVault(self)

    @cached_property
    def metrics(self):
        from .metrics import Metrics
        return Metrics(self.service)
