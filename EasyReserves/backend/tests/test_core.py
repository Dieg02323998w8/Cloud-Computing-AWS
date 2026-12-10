import pytest

from tests.conftest import H


def test_health_is_public(world):
    assert world.api("core").get("/core/health").json() == {"status": "ok", "service": "core"}


def test_requires_token(world):
    r = world.api("core").get("/core/accounts/me")
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHENTICATED"
    assert r.json()["error"]["request_id"]


def test_register_client_and_company_assigns_group_and_subscription(world):
    h, body = world.signup("cli1", "CLIENT")
    assert body["role"] == "CLIENT" and body["notifications"]["subscribed"]
    idp = world.clients["cognito-idp"]
    groups = idp.admin_list_groups_for_user(UserPoolId=world.pool, Username="cli1")["Groups"]
    assert [g["GroupName"] for g in groups] == ["CLIENT"]
    subs = world.clients["sns"].list_subscriptions_by_topic(TopicArn=world.topic)["Subscriptions"]
    assert subs[0]["Endpoint"] == "cli1@mail.test"
    attrs = world.clients["sns"].get_subscription_attributes(SubscriptionArn=subs[0]["SubscriptionArn"])["Attributes"]
    assert '"recipient_id": ["cli1"]' in attrs["FilterPolicy"]
    ho, bo = world.signup("org1", "COMPANY_OWNER", company_type="EVENTS")
    user = idp.admin_get_user(UserPoolId=world.pool, Username="org1")
    attrs = {a["Name"]: a["Value"] for a in user["UserAttributes"]}
    assert attrs["custom:company_id"] == "org1" and attrs["custom:company_type"] == "EVENTS"
    assert bo["company_id"] == "org1"


@pytest.mark.parametrize("role,status", [("PLATFORM_ADMIN", 403), ("COMPANY_ADMIN", 403), ("HACKER", 422)])
def test_cannot_self_assign_privileged_roles(world, role, status):
    world.cognito_user("evil", "evil@mail.test")
    r = world.api("core").post("/core/accounts", headers=H("evil"), json={
        "role": role, "name": "Evil", "country": "Colombia", "city": "Cali"})
    assert r.status_code == status


def test_duplicate_email_and_account(world):
    world.signup("a1", "CLIENT", email="same@mail.test")
    world.cognito_user("a2", "same@mail.test")
    r = world.api("core").post("/core/accounts", headers=H("a2", email="same@mail.test"), json={
        "role": "CLIENT", "name": "Otro", "country": "Colombia", "city": "Cali"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "EMAIL_EXISTS"
    r = world.api("core").post("/core/accounts", headers=H("a1", email="same@mail.test"), json={
        "role": "CLIENT", "name": "Otro", "country": "Colombia", "city": "Cali"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "DUPLICATE"


def test_company_requires_zone_type_and_nit(world):
    world.cognito_user("c1", "c1@mail.test")
    base = {"role": "COMPANY_OWNER", "name": "Empresa", "country": "Colombia", "city": "Cali",
            "company_type": "EVENTS", "owner_name": "Dueno", "nit": "900123456"}
    r = world.api("core").post("/core/accounts", headers=H("c1"), json=base)
    assert r.status_code == 422 and "zona" in r.json()["error"]["message"].lower()
    r = world.api("core").post("/core/accounts", headers=H("c1"), json={**base, "zone": "Pance", "company_type": "X"})
    assert r.status_code == 422


def test_profile_update_resubscribes_on_email_change(world):
    h, _ = world.signup("cli1", "CLIENT")
    r = world.api("core").put("/core/accounts/me", headers=h, json={"email": "nuevo@mail.test", "bio": "Hola"})
    assert r.status_code == 200 and r.json()["email"] == "nuevo@mail.test"
    emails = [s["Endpoint"] for s in world.clients["sns"].list_subscriptions_by_topic(TopicArn=world.topic)["Subscriptions"]]
    assert emails == ["nuevo@mail.test"]


def test_private_document_is_encrypted_and_only_owner_reads(world):
    h = world.customer("cli1")
    r = world.api("core").put("/core/accounts/me", headers=h, json={"document_type": "CC", "document_number": "1234567890"})
    assert r.json()["document"] == {"type": "CC", "number": "1234567890"}
    raw = world.repo("customer_documents").get("cli1")
    assert "1234567890" not in str(raw)
    pub = world.api("core").get("/core/profiles/cli1").text
    assert "1234567890" not in pub and "cli1@mail.test" not in pub


def test_public_profiles_hide_sensitive_data_and_filter(world):
    world.customer("cli1", phone="3001112222", address="Calle 1")
    world.organizer("org1")
    r = world.api("core").get("/core/profiles")
    text = r.text
    assert r.status_code == 200 and len(r.json()["items"]) == 2
    for secret in ("@mail.test", "3001112222", "Calle 1", "900123456"):
        assert secret not in text
    only = world.api("core").get("/core/profiles", params={"kind": "EVENTS"}).json()["items"]
    assert [p["id"] for p in only] == ["org1"]


def test_activity_only_when_shared(world):
    org = world.organizer("org1")
    cli = world.customer("cli1")
    ev = world.event(org)
    assert world.book(cli, ev["id"]).status_code == 201
    assert "activity" not in world.api("core").get("/core/profiles/cli1").json()
    world.api("core").put("/core/accounts/me", headers=cli, json={"show_activity": True})
    assert world.api("core").get("/core/profiles/cli1").json()["activity"][0]["event"] == "Tour al Pacifico"


def test_follow_and_unfollow(world):
    a, b = world.customer("a1"), world.customer("b1")
    assert world.api("core").post("/core/follows/b1", headers=a).status_code == 201
    assert [p["id"] for p in world.api("core").get("/core/follows", headers=a).json()["items"]] == ["b1"]
    assert world.api("core").post("/core/follows/a1", headers=a).status_code == 422
    assert world.api("core").delete("/core/follows/b1", headers=a).status_code == 204
    assert world.api("core").get("/core/follows", headers=a).json()["items"] == []


def test_notification_status_and_resubscribe(world):
    h = world.customer("cli1")
    st = world.api("core").get("/core/notifications/status", headers=h).json()
    assert st["subscribed"] is True
    assert world.api("core").post("/core/notifications/resubscribe", headers=h).json()["sent"] is True


def test_company_admin_lifecycle(world):
    owner = world.organizer("org1")
    api = world.api("core")
    r = api.post("/core/company/admins", headers=owner, json={"email": "adm@mail.test", "password": "ClaveSegura123", "name": "Ana"})
    assert r.status_code == 201, r.text
    aid = r.json()["id"]
    assert [a["email"] for a in api.get("/core/company/admins", headers=owner).json()["items"]] == ["adm@mail.test"]
    admin_h = H(aid, "COMPANY_ADMIN", "adm@mail.test", company_id="org1", company_type="EVENTS")
    assert api.get("/core/ledger", headers=admin_h).status_code == 200            # actua sobre la empresa
    assert api.post("/core/company/admins", headers=admin_h, json={
        "email": "x@mail.test", "password": "ClaveSegura123", "name": "X"}).status_code == 403  # no gestiona admins
    assert api.patch(f"/core/company/admins/{aid}", headers=owner, json={"active": False}).json()["active"] is False
    r = api.get("/core/ledger", headers=admin_h)
    assert r.status_code == 403 and "desactivada" in r.json()["error"]["message"]
    api.patch(f"/core/company/admins/{aid}", headers=owner, json={"active": True})
    assert api.get("/core/ledger", headers=admin_h).status_code == 200
    assert api.post("/core/company/admins", headers=owner, json={
        "email": "adm@mail.test", "password": "ClaveSegura123", "name": "Ana"}).status_code == 409
    assert api.post("/core/company/admins", headers=owner, json={"email": "z@mail.test", "password": "corta", "name": "Z"}).status_code == 422


def test_ledger_manual_summary_and_csv(world):
    h = world.organizer("org1")
    api = world.api("core")
    assert api.post("/core/ledger", headers=h, json={"kind": "INCOME", "amount": "50000", "note": "Venta mostrador"}).status_code == 201
    assert api.post("/core/ledger", headers=h, json={"kind": "EXPENSE", "amount": "20", "currency": "USD", "note": "Software"}).status_code == 201
    data = api.get("/core/ledger", headers=h).json()
    assert len(data["entries"]) == 2 and data["summary"]["balance"] == "-30000"
    assert data["entries"][0]["ts"] >= data["entries"][1]["ts"]                    # fecha descendente
    csv = api.get("/core/ledger/export", headers=h)
    assert csv.content.startswith(b"\xef\xbb\xbf") and b"\r\n" in csv.content and b"MANUAL_EXPENSE" in csv.content
    assert api.post("/core/ledger", headers=h, json={"kind": "INCOME", "amount": "-5"}).status_code == 422
    assert api.get("/core/ledger", headers=world.customer("cli1")).status_code == 403


def test_ledger_without_fx_is_not_equivalent(world):
    world.repo("fx_rates").delete("USD", "2026-12-06")
    h = world.organizer("org1")
    e = world.api("core").post("/core/ledger", headers=h, json={"kind": "INCOME", "amount": "10", "currency": "USD"}).json()
    assert e["conversion_available"] is False and "equivalent" not in e
    s = world.api("core").get("/core/ledger", headers=h).json()["summary"]
    assert s["unconverted_entries"] == 1


def test_audit_owner_and_own_history(world):
    h = world.organizer("org1")
    api = world.api("core")
    api.post("/core/ledger", headers=h, json={"kind": "INCOME", "amount": "1000"})
    items = api.get("/core/audit", headers=h).json()["items"]
    assert {"ACCOUNT_CREATED", "LEDGER_MANUAL"} <= {i["action"] for i in items}
    assert api.get("/core/audit", params={"action": "LEDGER_MANUAL"}, headers=h).json()["items"][0]["actor_id"] == "org1"
    assert api.get("/core/audit/me", headers=h).json()["items"]
    assert api.get("/core/audit", headers=world.customer("cli1")).status_code == 403


def test_media_upload_url_limits(world):
    h = world.customer("cli1")
    api = world.api("core")
    ok = api.post("/core/media/upload-url", headers=h, json={"content_type": "image/png", "size": 1000})
    assert ok.status_code == 200 and ok.json()["key"].startswith("u/cli1/") and ok.json()["public_path"].startswith("/medios/")
    assert api.post("/core/media/upload-url", headers=h, json={"content_type": "application/pdf", "size": 10}).status_code == 422
    assert api.post("/core/media/upload-url", headers=h, json={"content_type": "image/png", "size": 9_000_000}).status_code == 422


def test_fx_latest_and_refresh(world):
    api = world.api("core")
    h = world.customer("cli1")
    assert api.get("/core/fx/latest", headers=h).json()["rates"]["COP"] == "4000"
    c = world.container("core")
    c.fx.fetcher = lambda: {"COP": "4100", "EUR": "0.91"}
    assert c.fx.refresh()["rates"]["COP"] == "4100"
    c.fx.fetcher = lambda: (_ for _ in ()).throw(RuntimeError("down"))
    assert c.fx.refresh() is None  # se conserva la ultima tasa
    assert world.repo("fx_rates").query("USD", forward=False, limit=1)[0]["rates"]["COP"] == "4100"


def test_scheduled_event_refreshes_fx(world, monkeypatch):
    import core.handler as h
    monkeypatch.setattr(h.app.state, "container", world.container("core"))
    h.app.state.container.fx.fetcher = lambda: {"COP": "4200"}
    assert h.handler({"source": "aws.events", "detail-type": "Scheduled Event"}, None) == {
        "refreshed": True, "date": h.app.state.container.fx.latest()["date"] if False else h.handler({"source": "aws.events"}, None)["date"]}


def test_reviews_require_attendance_and_are_unique(world):
    org, cli = world.organizer("org1"), world.customer("cli1")
    ev = world.event(org)
    b = world.book(cli, ev["id"]).json()
    api = world.api("core")
    body = {"target_type": "EVENT", "target_id": ev["id"], "rating": 5, "comment": "Genial"}
    assert api.post("/core/reviews", headers=cli, json=body).status_code == 403          # sin asistencia
    assert world.api("events").post(f"/events/{ev['id']}/bookings/{b['id']}/attendance", headers=org).status_code == 200
    assert api.post("/core/reviews", headers=cli, json=body).status_code == 201
    assert api.post("/core/reviews", headers=cli, json=body).status_code == 409
    assert api.post("/core/reviews", headers=cli, json={**body, "rating": 6}).status_code == 422
    res = api.get("/core/reviews", params={"target_id": ev["id"]}).json()
    assert res["summary"] == {"count": 1, "average": 5.0}
    assert api.post("/core/reviews", headers=org, json=body).status_code == 403          # solo clientes


def test_invalid_json_is_400(world):
    r = world.api("core").post("/core/accounts", headers={**H("x"), "content-type": "application/json"}, content=b"{no")
    assert r.status_code == 400 and r.json()["error"]["code"] == "BAD_REQUEST"


def test_local_auth_refuses_to_start_inside_aws(monkeypatch):
    from shared.app_factory import create_app
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "er-prod-core")
    with pytest.raises(RuntimeError):
        create_app("core", [])
