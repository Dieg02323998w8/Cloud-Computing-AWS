"""Capa de datos: Repository (abstracta) y DynamoRepository.

El modo ('R', 'W' o 'RW') y el permiso de scan reflejan la politica IAM de cada Lambda
(shared/permissions.json), de modo que un acceso no permitido falla en pruebas y no solo en AWS.
"""
from __future__ import annotations

import abc
from decimal import Decimal
from typing import Any

from boto3.dynamodb.types import TypeDeserializer, TypeSerializer

_SER = TypeSerializer()
_DES = TypeDeserializer()


class ConditionFailed(Exception):
    """La condicion de una escritura condicional no se cumplio."""


class TransactionFailed(Exception):
    def __init__(self, reasons: list[str]):
        super().__init__(",".join(reasons))
        self.reasons = reasons


class AccessDenied(Exception):
    """Operacion no permitida por el modo del repositorio (equivale a un AccessDenied de IAM)."""


def clean(value):
    """Quita None, convierte float a Decimal y deja el objeto listo para serializar."""
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items() if v is not None}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value if v is not None]
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, set):
        return {clean(v) for v in value}
    return value


def normalize(value):
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {k: normalize(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [normalize(v) for v in value]
    if isinstance(value, set):
        return sorted(normalize(v) for v in value)
    return value


def to_item(py: dict) -> dict:
    return {k: _SER.serialize(v) for k, v in clean(py).items()}


def from_item(item: dict) -> dict:
    return {k: normalize(_DES.deserialize(v)) for k, v in item.items()}


def _values(values: dict | None) -> dict:
    return {k: _SER.serialize(clean(v)) for k, v in (values or {}).items()}


class Repository(abc.ABC):
    @abc.abstractmethod
    def get(self, hash_value, range_value=None) -> dict | None: ...

    @abc.abstractmethod
    def put(self, item: dict, **kw) -> dict: ...

    @abc.abstractmethod
    def delete(self, hash_value, range_value=None, **kw) -> None: ...


class DynamoRepository(Repository):
    def __init__(self, client, table_name: str, spec: dict, mode: str = "RW", scan: bool = False, name: str = ""):
        self.client = client
        self.table = table_name
        self.spec = spec
        self.name = name or table_name
        self.mode = mode
        self.can_scan = scan
        self.hash = spec["hash"]
        self.range = spec.get("range")

    # ---- control de acceso -------------------------------------------------
    def _need(self, flag: str) -> None:
        if flag not in self.mode:
            raise AccessDenied(f"{self.name}: se requiere modo {flag}, el servicio tiene '{self.mode}'")

    def _key(self, hash_value, range_value=None) -> dict:
        key = {self.hash: hash_value}
        if self.range:
            key[self.range] = range_value
        return to_item(key)

    # ---- operaciones basicas ----------------------------------------------
    def get(self, hash_value, range_value=None) -> dict | None:
        self._need("R")
        resp = self.client.get_item(TableName=self.table, Key=self._key(hash_value, range_value), ConsistentRead=True)
        item = resp.get("Item")
        return from_item(item) if item else None

    def put(self, item: dict, *, condition: str | None = None, names: dict | None = None,
            values: dict | None = None) -> dict:
        self._need("W")
        args: dict[str, Any] = {"TableName": self.table, "Item": to_item(item)}
        if condition:
            args["ConditionExpression"] = condition
            if names:
                args["ExpressionAttributeNames"] = names
            if values:
                args["ExpressionAttributeValues"] = _values(values)
        try:
            self.client.put_item(**args)
        except self.client.exceptions.ConditionalCheckFailedException as exc:
            raise ConditionFailed(self.name) from exc
        return item

    def put_new(self, item: dict) -> dict:
        """Inserta solo si la clave no existe."""
        return self.put(item, condition="attribute_not_exists(#h)", names={"#h": self.hash})

    def update(self, hash_value, range_value=None, *, expr: str, names: dict | None = None,
               values: dict | None = None, condition: str | None = None) -> dict:
        self._need("W")
        args: dict[str, Any] = {"TableName": self.table, "Key": self._key(hash_value, range_value),
                                "UpdateExpression": expr, "ReturnValues": "ALL_NEW"}
        if condition:
            args["ConditionExpression"] = condition
        if names:
            args["ExpressionAttributeNames"] = names
        if values:
            args["ExpressionAttributeValues"] = _values(values)
        try:
            resp = self.client.update_item(**args)
        except self.client.exceptions.ConditionalCheckFailedException as exc:
            raise ConditionFailed(self.name) from exc
        return from_item(resp["Attributes"])

    def delete(self, hash_value, range_value=None, *, condition: str | None = None,
               names: dict | None = None, values: dict | None = None) -> None:
        self._need("W")
        args: dict[str, Any] = {"TableName": self.table, "Key": self._key(hash_value, range_value)}
        if condition:
            args["ConditionExpression"] = condition
            if names:
                args["ExpressionAttributeNames"] = names
            if values:
                args["ExpressionAttributeValues"] = _values(values)
        try:
            self.client.delete_item(**args)
        except self.client.exceptions.ConditionalCheckFailedException as exc:
            raise ConditionFailed(self.name) from exc

    # ---- consultas ---------------------------------------------------------
    def query(self, hash_value, *, index: str | None = None, range_cond: tuple | None = None,
              forward: bool = True, limit: int | None = None, filter_expr: str | None = None,
              names: dict | None = None, values: dict | None = None) -> list[dict]:
        self._need("R")
        if index:
            gsi = self.spec["gsis"][index]
            hash_attr, range_attr = gsi["hash"], gsi.get("range")
        else:
            hash_attr, range_attr = self.hash, self.range
        nm = {"#hk": hash_attr, **(names or {})}
        vals = {":hk": hash_value, **(values or {})}
        cond = "#hk = :hk"
        if range_cond:
            if not range_attr:
                raise ValueError("El indice no tiene clave de ordenacion")
            nm["#rk"] = range_attr
            op, *args = range_cond
            if op == "between":
                vals[":r1"], vals[":r2"] = args
                cond += " AND #rk BETWEEN :r1 AND :r2"
            elif op == "begins_with":
                vals[":r1"] = args[0]
                cond += " AND begins_with(#rk, :r1)"
            else:
                sym = {"eq": "=", "gt": ">", "gte": ">=", "lt": "<", "lte": "<="}[op]
                vals[":r1"] = args[0]
                cond += f" AND #rk {sym} :r1"
        params: dict[str, Any] = {"TableName": self.table, "KeyConditionExpression": cond,
                                  "ExpressionAttributeNames": nm, "ExpressionAttributeValues": _values(vals),
                                  "ScanIndexForward": forward}
        if index:
            params["IndexName"] = index
        else:
            params["ConsistentRead"] = True
        if filter_expr:
            params["FilterExpression"] = filter_expr
        out: list[dict] = []
        while True:
            resp = self.client.query(**params)
            out.extend(from_item(i) for i in resp.get("Items", []))
            if limit and len(out) >= limit:
                return out[:limit]
            if "LastEvaluatedKey" not in resp:
                return out
            params["ExclusiveStartKey"] = resp["LastEvaluatedKey"]

    def scan(self, *, limit: int | None = None, filter_expr: str | None = None,
             names: dict | None = None, values: dict | None = None) -> list[dict]:
        self._need("R")
        if not self.can_scan:
            raise AccessDenied(f"{self.name}: scan no permitido")
        params: dict[str, Any] = {"TableName": self.table}
        if filter_expr:
            params["FilterExpression"] = filter_expr
        if names:
            params["ExpressionAttributeNames"] = names
        if values:
            params["ExpressionAttributeValues"] = _values(values)
        out: list[dict] = []
        while True:
            resp = self.client.scan(**params)
            out.extend(from_item(i) for i in resp.get("Items", []))
            if limit and len(out) >= limit:
                return out[:limit]
            if "LastEvaluatedKey" not in resp:
                return out
            params["ExclusiveStartKey"] = resp["LastEvaluatedKey"]

    # ---- operaciones para transacciones -----------------------------------
    def t_put(self, item: dict, *, condition: str | None = None, names: dict | None = None,
              values: dict | None = None) -> dict:
        self._need("W")
        op: dict[str, Any] = {"TableName": self.table, "Item": to_item(item)}
        if condition:
            op["ConditionExpression"] = condition
            if names:
                op["ExpressionAttributeNames"] = names
            if values:
                op["ExpressionAttributeValues"] = _values(values)
        return {"Put": op}

    def t_update(self, hash_value, range_value=None, *, expr: str, names: dict | None = None,
                 values: dict | None = None, condition: str | None = None) -> dict:
        self._need("W")
        op: dict[str, Any] = {"TableName": self.table, "Key": self._key(hash_value, range_value),
                              "UpdateExpression": expr}
        if condition:
            op["ConditionExpression"] = condition
        if names:
            op["ExpressionAttributeNames"] = names
        if values:
            op["ExpressionAttributeValues"] = _values(values)
        return {"Update": op}


def transact(client, ops: list[dict]) -> None:
    """Ejecuta una transaccion. Si se cancela, TransactionFailed lleva el codigo por operacion."""
    try:
        client.transact_write_items(TransactItems=ops)
    except client.exceptions.TransactionCanceledException as exc:
        reasons = [r.get("Code", "None") for r in exc.response.get("CancellationReasons", [])]
        raise TransactionFailed(reasons) from exc
