import importlib
import json

import pytest

from tests.conftest import SERVICES
from tests.test_security import gw_event


@pytest.mark.parametrize("service", SERVICES)
def test_each_lambda_handler_serves_health_through_api_gateway_events(world, monkeypatch, service):
    mod = importlib.import_module(f"{service}.handler")
    monkeypatch.setattr(mod.app.state, "container", world.container(service))
    res = mod.handler(gw_event("GET", f"/{service}/health"), None)
    assert res["statusCode"] == 200 and json.loads(res["body"]) == {"status": "ok", "service": service}


def test_fleet_updates_and_logs_are_pure_json(world, capsys):
    bus = world.transport()
    api = world.api("transport")
    v = api.post("/transport/vehicles", headers=bus, json={"type": "Van", "capacity": 8, "rate": "10", "currency": "USD"}).json()
    assert api.put(f"/transport/vehicles/{v['id']}", headers=bus, json={"rate": "12.5", "currency": "USD", "available": False}).json()["rate"] == "12.50"
    d = api.post("/transport/drivers", headers=bus, json={"name": "Luis", "license": "LIC123"}).json()
    assert api.put(f"/transport/drivers/{d['id']}", headers=bus, json={"vehicle_id": v["id"]}).json()["vehicle_id"] == v["id"]
    assert api.delete(f"/transport/drivers/{d['id']}", headers=bus).status_code == 204
    # los logs salen como una linea JSON por stdout (los filtros de metricas y EMF la leen sin prefijos)
    lines = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l.startswith("{")]
    assert lines and all({"level", "service", "request_id"} <= set(l) for l in lines if "_aws" not in l)
