import json
import re

import pytest

from shared.container import PERMISSIONS, TABLES
from shared.repository import AccessDenied
from tests.conftest import SERVICES, H

PUBLIC = {("GET", "/core/health"), ("GET", "/core/profiles"), ("GET", "/core/profiles/{uid}"), ("GET", "/core/reviews"),
          ("GET", "/events"), ("GET", "/events/{event_id}"), *{("GET", f"/{s}/health") for s in SERVICES}}
ANY_AUTHENTICATED = {("POST", "/core/accounts"), ("GET", "/core/accounts/me"), ("PUT", "/core/accounts/me"),
                     ("GET", "/core/notifications/status"), ("POST", "/core/notifications/resubscribe"),
                     ("GET", "/core/follows"), ("POST", "/core/follows/{uid}"), ("DELETE", "/core/follows/{uid}"),
                     ("POST", "/core/media/upload-url"), ("GET", "/core/fx/latest"), ("GET", "/core/audit/me")}


def all_routes(world):
    for s in SERVICES:
        spec = world.api(s).get("/openapi.json").json()
        for path, methods in spec["paths"].items():
            for m in methods:
                yield s, m.upper(), path


def test_every_route_is_protected_with_correct_status(world):
    checked = 0
    for s, method, path in all_routes(world):
        if (method, path) in PUBLIC:
            continue
        url = re.sub(r"\{[^}]+\}", "x", path)
        api = world.api(s)
        no_token = api.request(method, url, json={})
        assert no_token.status_code == 401, (s, method, path, no_token.status_code)
        if (method, path) in ANY_AUTHENTICATED:
            continue
        wrong = api.request(method, url, json={}, headers=H("pa", "PLATFORM_ADMIN"))
        assert wrong.status_code == 403, (s, method, path, wrong.status_code)
        checked += 1
    assert checked > 60


def test_company_type_and_client_boundaries(world):
    cli, org, hotel, bus = world.customer(), world.organizer(), world.lodging(), world.transport()
    assert world.api("client").get("/client/home", headers=org).status_code == 403
    assert world.api("events").get("/events/mine", headers=hotel).status_code == 403
    assert world.api("lodging").get("/lodging/requests", headers=bus).status_code == 403
    assert world.api("transport").get("/transport/vehicles", headers=hotel).status_code == 403
    assert world.api("core").get("/core/ledger", headers=cli).status_code == 403


def test_cross_company_resources_are_forbidden(world):
    a, b = world.organizer("orga"), world.organizer("orgb")
    ev = world.event(a)
    api = world.api("events")
    for method, url in (("get", f"/events/{ev['id']}/bookings"), ("get", f"/events/{ev['id']}/waitlist"),
                        ("get", f"/events/{ev['id']}/promo-codes"), ("post", f"/events/{ev['id']}/unpublish")):
        assert getattr(api, method)(url, headers=b).status_code == 403, url


def test_body_ids_are_never_trusted(world):
    org, cli = world.organizer(), world.customer("cli1")
    ev = world.event(org)
    r = world.api("client").post("/client/bookings", headers={**cli, "Idempotency-Key": "k"}, json={
        "event_id": ev["id"], "quantity": 1, "customer_id": "someone-else", "company_id": "evil"})
    assert r.status_code == 201 and r.json()["company_id"] == "org1"
    assert world.repo("bookings").get(r.json()["id"])["customer_id"] == "cli1"


# ---- permisos R/W espejo de IAM ---------------------------------------------------------------
def test_matrix_covers_all_tables_and_valid_modes():
    assert set(PERMISSIONS["tables"]) == set(TABLES)
    for grants in PERMISSIONS["tables"].values():
        assert set(grants) <= set(SERVICES) and set(grants.values()) <= {"R", "W", "RW"}


@pytest.mark.parametrize("service,table", [(s, t) for t, g in PERMISSIONS["tables"].items() for s in SERVICES if s not in g])
def test_denied_tables_raise(world, service, table):
    with pytest.raises(AccessDenied):
        world.container(service).repo(table)


def test_read_only_and_write_only_modes(world):
    lodging = world.container("lodging")
    with pytest.raises(AccessDenied):
        lodging.repo("events").put({"id": "x"})
    with pytest.raises(AccessDenied):
        lodging.repo("ledger").query("any")                 # ledger es solo escritura para lodging
    client = world.container("client")
    with pytest.raises(AccessDenied):
        client.repo("customer_documents").get("x")          # el cliente solo escribe documentos
    with pytest.raises(AccessDenied):
        client.repo("users").put({"id": "x"})
    with pytest.raises(AccessDenied):
        client.repo("events").scan()                        # scan solo para core sobre users
    assert world.container("core").repo("users").can_scan


def test_scan_only_core_users(world):
    assert PERMISSIONS["scan"] == {"core": ["users"]}


# ---- API Gateway HTTP API + authorizer JWT, via Mangum -----------------------------------------------
def gw_event(method, path, claims=None, body=None, headers=None):
    return {"version": "2.0", "routeKey": f"{method} {path}", "rawPath": path, "rawQueryString": "",
            "headers": {"content-type": "application/json", **(headers or {})},
            "requestContext": {"accountId": "1", "apiId": "a", "domainName": "x", "domainPrefix": "x",
                               "http": {"method": method, "path": path, "protocol": "HTTP/1.1", "sourceIp": "1.1.1.1",
                                        "userAgent": "t"}, "requestId": "r", "routeKey": f"{method} {path}",
                               "stage": "$default", "time": "t", "timeEpoch": 1,
                               **({"authorizer": {"jwt": {"claims": claims, "scopes": None}}} if claims else {})},
            "body": json.dumps(body) if body is not None else None, "isBase64Encoded": False}


def test_lambda_handler_reads_claims_from_jwt_authorizer(world, monkeypatch):
    monkeypatch.delenv("AUTH_MODE")
    import core.handler as ch
    monkeypatch.setattr(ch.app.state, "container", world.container("core"))
    world.cognito_user("u1", "u1@mail.test")
    claims = {"sub": "u1", "email": "u1@mail.test", "cognito:groups": "[CLIENT]"}
    ev = gw_event("POST", "/core/accounts", claims, {"role": "CLIENT", "name": "Uno", "country": "Colombia", "city": "Cali"})
    res = ch.handler(ev, None)
    assert res["statusCode"] == 201, res
    me = ch.handler(gw_event("GET", "/core/accounts/me", claims), None)
    assert json.loads(me["body"])["email"] == "u1@mail.test"
    assert ch.handler(gw_event("GET", "/core/accounts/me"), None)["statusCode"] == 401       # sin claims
    assert ch.handler(gw_event("GET", "/core/health"), None)["statusCode"] == 200


def test_header_based_auth_is_ignored_outside_local_mode(world, monkeypatch):
    monkeypatch.delenv("AUTH_MODE")
    import events.handler as eh
    monkeypatch.setattr(eh.app.state, "container", world.container("events"))
    forged = gw_event("GET", "/events/mine", None, headers={"x-test-user": "o", "x-test-groups": "COMPANY_OWNER"})
    assert eh.handler(forged, None)["statusCode"] == 401


def test_groups_claim_formats(world):
    from shared.auth import parse_groups, pick_role
    assert parse_groups("[COMPANY_ADMIN CLIENT]") == ("COMPANY_ADMIN", "CLIENT")
    assert pick_role(parse_groups("[CLIENT, COMPANY_OWNER]")) == "COMPANY_OWNER"
    assert pick_role(()) is None


def test_internal_errors_hide_details_and_have_request_id(world):
    c = world.container("events")
    c._clients["dynamodb"] = None
    from fastapi.testclient import TestClient
    import events.app as ea
    r = TestClient(ea.build_app(c), raise_server_exceptions=False).get("/events")
    assert r.status_code == 500 and r.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "NoneType" not in r.text and r.json()["error"]["request_id"]


def test_throttle_error_class_exists():
    from shared.errors import ThrottledError
    assert ThrottledError.status == 429 and ThrottledError.code == "THROTTLED"
