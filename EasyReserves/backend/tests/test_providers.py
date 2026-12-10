import pytest

from tests.conftest import H


@pytest.fixture
def scene(world):
    """Organizador, hotel y transportista en la misma ciudad y zona, con un evento."""
    org, hotel, bus = world.organizer(), world.lodging(base_currency="USD"), world.transport()
    ev = world.event(org, capacity=100)
    return world, org, hotel, bus, ev


def link(world, org, ev, provider_id):
    return world.api("events").post(f"/events/{ev['id']}/links", json={"provider_id": provider_id}, headers=org)


def test_provider_search_same_city_and_zone_only(world):
    org = world.organizer()
    world.lodging("hotel1")
    world.signup("hotel2", "COMPANY_OWNER", company_type="LODGING", zone="Centro")          # otra zona
    world.signup("bus1", "COMPANY_OWNER", company_type="TRANSPORT")
    ev = world.event(org)
    api = world.api("events")
    found = api.get("/events/providers", params={"type": "LODGING", "event_id": ev["id"]}, headers=org).json()["items"]
    assert [p["id"] for p in found] == ["hotel1"]
    assert [p["id"] for p in api.get("/events/providers", params={"type": "TRANSPORT"}, headers=org).json()["items"]] == ["bus1"]
    assert api.get("/events/providers", params={"type": "X"}, headers=org).status_code == 422
    assert "@" not in api.get("/events/providers", params={"type": "LODGING"}, headers=org).text


def test_company_without_zone_cannot_be_linked(world):
    from shared.text import city_zone_key
    org = world.organizer()
    world.lodging("hotel1")
    world.repo("users").update("hotel1", expr="REMOVE city_zone, #z", names={"#z": "zone"})
    ev = world.event(org)
    assert world.api("events").get("/events/providers", params={"type": "LODGING", "event_id": ev["id"]}, headers=org).json()["items"] == []
    assert link(world, org, ev, "hotel1").status_code == 422


def test_link_flow_rules(scene):
    world, org, hotel, bus, ev = scene
    r = link(world, org, ev, "hotel1")
    assert r.status_code == 201 and r.json()["id"] == f"{ev['id']}#hotel1" and r.json()["status"] == "PENDING"
    assert link(world, org, ev, "hotel1").json()["error"]["code"] == "DUPLICATE"
    assert link(world, world.organizer("org2"), ev, "hotel1").status_code == 403                # no es el dueno
    assert link(world, org, ev, "nobody").status_code == 404
    assert any(m["recipient_id"] == "hotel1" for m in world.published)                           # aviso al proveedor
    lodging = world.api("lodging")
    inbox = lodging.get("/lodging/links", headers=hotel).json()["items"]
    assert len(inbox) == 1
    lid = inbox[0]["id"].replace("#", "%23")
    assert lodging.post(f"/lodging/links/{lid}/accept", headers=bus).status_code == 403        # tipo incorrecto
    assert lodging.post(f"/lodging/links/{lid}/accept", headers=world.lodging("hotel9")).status_code == 404   # solo destinatario
    ok = lodging.post(f"/lodging/links/{lid}/accept", headers=hotel)
    assert ok.json()["status"] == "ACCEPTED" and ok.json()["decided_by"] == "hotel1"
    assert lodging.post(f"/lodging/links/{lid}/reject", headers=hotel).json()["error"]["code"] == "INVALID_STATE"   # definitiva
    assert any(m["recipient_id"] == "org1" and "Vinculacion" in m["subject"] for m in world.published)
    assert world.api("events").get("/events/links", headers=org).json()["items"][0]["status"] == "ACCEPTED"
    assert any(i["action"] == "LINK_ACCEPTED" for i in world.api("core").get("/core/audit", headers=hotel).json()["items"])


def setup_catalog(world, org, hotel, bus, ev):
    for pid, api, h in (("hotel1", "lodging", hotel), ("bus1", "transport", bus)):
        link(world, org, ev, pid)
        lid = f"{ev['id']}%23{pid}"
        assert world.api(api).post(f"/{api}/links/{lid}/accept", headers=h).status_code == 200
    acc = world.api("lodging").post("/lodging/accommodations", headers=hotel, json={
        "name": "Hotel Pance", "rate": "50", "currency": "USD", "capacity": 4, "services": ["wifi"]}).json()
    veh = world.api("transport").post("/transport/vehicles", headers=bus, json={
        "type": "Buseta", "capacity": 20, "rate": "300000", "currency": "COP"}).json()
    return acc, veh


def test_catalog_crud_and_ownership(scene):
    world, org, hotel, bus, ev = scene
    api = world.api("lodging")
    a = api.post("/lodging/accommodations", headers=hotel, json={"name": "Cabana", "rate": "80.5", "currency": "USD", "capacity": 3}).json()
    assert a["rate"] == "80.50" and a["status"] == "PUBLISHED" and a["city_zone"]
    assert api.put(f"/lodging/accommodations/{a['id']}", headers=hotel, json={"published": False, "rate": "90"}).json()["status"] == "DRAFT"
    assert api.put(f"/lodging/accommodations/{a['id']}", headers=world.lodging("hotel2"), json={"name": "Hack"}).status_code == 403
    assert api.post("/lodging/accommodations", headers=hotel, json={"name": "X", "rate": "-1", "currency": "USD", "capacity": 1}).status_code == 422
    assert api.get("/lodging/accommodations", headers=bus).status_code == 403
    assert api.delete(f"/lodging/accommodations/{a['id']}", headers=hotel).status_code == 204
    t = world.api("transport")
    v = t.post("/transport/vehicles", headers=bus, json={"type": "Van", "capacity": 10, "rate": "1", "currency": "COP"}).json()
    d = t.post("/transport/drivers", headers=bus, json={"name": "Luis", "license": "LIC123456", "vehicle_id": v["id"]}).json()
    assert t.get("/transport/drivers", headers=bus).json()["items"][0]["license"] == "LIC123456"
    assert t.post("/transport/drivers", headers=bus, json={"name": "Zoe", "license": "L1234", "vehicle_id": "otro"}).status_code == 404
    assert t.put(f"/transport/drivers/{d['id']}", headers=bus, json={"active": False}).json()["active"] is False
    assert t.delete(f"/transport/vehicles/{v['id']}", headers=world.transport("bus2")).status_code == 403
    assert "LIC123456" not in str(world.api("core").get("/core/audit", headers=bus).json())     # la licencia no va a la bitacora


def test_package_options_only_accepted_providers(scene):
    world, org, hotel, bus, ev = scene
    cli = world.customer("cli1")
    world.api("lodging").post("/lodging/accommodations", headers=hotel, json={"name": "Sin vincular", "rate": "1", "currency": "USD", "capacity": 2})
    assert world.api("client").get(f"/client/events/{ev['id']}/package-options", headers=cli).json() == {"lodging": [], "transport": []}
    acc, veh = setup_catalog(world, org, hotel, bus, ev)
    opts = world.api("client").get(f"/client/events/{ev['id']}/package-options", headers=cli).json()
    assert [a["id"] for a in opts["lodging"]] == [acc["id"]] or acc["id"] in [a["id"] for a in opts["lodging"]]
    assert [v["id"] for v in opts["transport"]] == [veh["id"]]
    assert all("company_id" not in a for a in opts["lodging"])


def test_integral_quote_and_booking_creates_pending_requests(scene):
    world, org, hotel, bus, ev = scene
    acc, veh = setup_catalog(world, org, hotel, bus, ev)
    cli = world.customer("cli1", base_currency="USD")
    body = {"event_id": ev["id"], "quantity": 45, "kind": "ESCOLAR",
            "lodging": {"accommodation_id": acc["id"], "nights": 2, "units": 12}, "transport": {"vehicle_id": veh["id"]}}
    q = world.api("client").post("/client/bookings/quote", json=body, headers=cli).json()
    # evento 45 x 100000 -20% = 3.600.000; hospedaje 50 USD x2 x12 = 1200 USD = 4.800.000; transporte ceil(45/20)=3 x 300000 = 900.000
    assert q["estimate"] and q["breakdown"]["event_total"] == "3600000"
    assert q["breakdown"]["lodging_base"] == "4800000" and q["breakdown"]["transport_base"] == "900000"
    assert q["total"] == "9300000"
    assert [s["units"] for s in q["services"]] == [12, 3]
    assert q["equivalent"]["currency"] == "USD" and q["equivalent"]["informative"] and q["equivalent"]["total"] == "2325.00"
    r = world.api("client").post("/client/bookings/integral", json=body, headers={**cli, "Idempotency-Key": "int-1"})
    assert r.status_code == 201, r.text
    b = r.json()
    assert b["total"] == "9300000" and {s["kind"]: s["status"] for s in b["service_requests"]} == {"LODGING": "PENDING", "TRANSPORT": "PENDING"}
    assert world.repo("events").get(ev["id"])["reserved"] == 45
    assert any(m["recipient_id"] == "hotel1" and "solicitud" in m["subject"].lower() for m in world.published)
    assert any(m["recipient_id"] == "bus1" for m in world.published)
    assert len(world.api("client").get("/client/service-requests", headers=cli).json()["items"]) == 2
    again = world.api("client").post("/client/bookings/integral", json=body, headers={**cli, "Idempotency-Key": "int-1"})
    assert again.status_code == 200 and len(world.repo("service_requests").scan()) == 2


def test_integral_rejects_unlinked_or_insufficient(scene):
    world, org, hotel, bus, ev = scene
    cli = world.customer("cli1")
    acc = world.api("lodging").post("/lodging/accommodations", headers=hotel, json={"name": "Hotel", "rate": "10", "currency": "USD", "capacity": 2}).json()
    body = {"event_id": ev["id"], "quantity": 4, "lodging": {"accommodation_id": acc["id"], "nights": 1, "units": 1}}
    assert world.api("client").post("/client/bookings/integral", json=body, headers=cli).status_code == 422   # sin vinculo
    assert world.api("client").post("/client/bookings/integral", json={"event_id": ev["id"], "quantity": 2}, headers=cli).status_code == 422


def test_free_code_zeroes_integral_package(scene):
    world, org, hotel, bus, ev = scene
    acc, veh = setup_catalog(world, org, hotel, bus, ev)
    world.api("events").post(f"/events/{ev['id']}/promo-codes", json={"code": "TODO", "free": True}, headers=org)
    cli = world.customer("cli1")
    r = world.api("client").post("/client/bookings/integral", headers={**cli, "Idempotency-Key": "z"}, json={
        "event_id": ev["id"], "quantity": 2, "kind": "PAREJA", "promo_code": "TODO",
        "lodging": {"accommodation_id": acc["id"], "nights": 1, "units": 1}, "transport": {"vehicle_id": veh["id"]}})
    assert r.json()["total"] == "0" and all(s["client_amount"] == "0" for s in r.json()["service_requests"])


def test_accept_creates_income_expense_and_client_charge_with_frozen_rate(scene):
    world, org, hotel, bus, ev = scene
    acc, veh = setup_catalog(world, org, hotel, bus, ev)
    cli = world.customer("cli1")
    world.api("events").post(f"/events/{ev['id']}/promo-codes", json={"code": "P10", "percent": 10}, headers=org)
    b = world.api("client").post("/client/bookings/integral", headers={**cli, "Idempotency-Key": "a"}, json={
        "event_id": ev["id"], "quantity": 2, "kind": "PAREJA", "promo_code": "P10",
        "lodging": {"accommodation_id": acc["id"], "nights": 1, "units": 1}}).json()
    req = b["service_requests"][0]
    world.seed_fx({"COP": "8000", "EUR": "0.9"}, date="2026-12-07")            # la tasa cambia despues de reservar
    api = world.api("lodging")
    assert api.get("/lodging/requests", params={"status": "PENDING"}, headers=hotel).json()["items"][0]["id"] == req["id"]
    ok = api.post(f"/lodging/requests/{req['id']}/accept", headers=hotel)
    assert ok.json()["status"] == "ACCEPTED"
    prov = [e for e in world.repo("ledger").query("hotel1") if e["type"] == "SERVICE_INCOME"][0]
    assert prov["amount"] == "50.00" and prov["currency"] == "USD"                              # ingreso completo, moneda original
    exp = [e for e in world.repo("ledger").query("org1") if e["type"] == "SERVICE_EXPENSE"][0]
    assert exp["amount"] == "-50.00" and exp["currency"] == "USD"                                  # importe original conservado
    assert exp["equivalent"] == "-200000" and exp["rate"] == "4000" and exp["fx_date"] == "2026-12-06"   # tasa congelada
    charge = [e for e in world.repo("ledger").query("org1") if e["type"] == "SERVICE_INCOME"][0]
    assert charge["amount"] == "180000"                                                          # cobro rebajado 10%
    assert api.post(f"/lodging/requests/{req['id']}/accept", headers=hotel).json()["error"]["code"] == "INVALID_STATE"
    assert any(m["recipient_id"] == "cli1" and "aceptado" in m["subject"] for m in world.published)
    assert world.api("lodging").get("/lodging/dashboard", headers=hotel).json()["requests"]["ACCEPTED"] == 1


def test_reject_creates_no_entries_and_only_recipient_decides(scene):
    world, org, hotel, bus, ev = scene
    acc, veh = setup_catalog(world, org, hotel, bus, ev)
    cli = world.customer("cli1")
    b = world.api("client").post("/client/bookings/integral", headers={**cli, "Idempotency-Key": "r"}, json={
        "event_id": ev["id"], "quantity": 2, "kind": "PAREJA", "transport": {"vehicle_id": veh["id"]}}).json()
    rid = b["service_requests"][0]["id"]
    t = world.api("transport")
    assert t.post(f"/transport/requests/{rid}/reject", headers=world.transport("bus2")).status_code == 404
    assert world.api("lodging").post(f"/lodging/requests/{rid}/reject", headers=hotel).status_code == 404
    assert t.post(f"/transport/requests/{rid}/reject", headers=bus).json()["status"] == "REJECTED"
    assert [e["type"] for e in world.repo("ledger").query("bus1")] == []
    assert [e["type"] for e in world.repo("ledger").query("org1")] == ["SALE"]


def test_cancel_booking_cancels_requests_and_refunds_what_was_paid(scene):
    world, org, hotel, bus, ev = scene
    acc, veh = setup_catalog(world, org, hotel, bus, ev)
    cli = world.customer("cli1")
    b = world.api("client").post("/client/bookings/integral", headers={**cli, "Idempotency-Key": "c"}, json={
        "event_id": ev["id"], "quantity": 2, "kind": "PAREJA",
        "lodging": {"accommodation_id": acc["id"], "nights": 1, "units": 1}, "transport": {"vehicle_id": veh["id"]}}).json()
    reqs = {r["kind"]: r["id"] for r in b["service_requests"]}
    world.api("lodging").post(f"/lodging/requests/{reqs['LODGING']}/accept", headers=hotel)       # uno aceptado, otro pendiente
    r = world.api("client").post(f"/client/bookings/{b['id']}/cancel", headers=cli)
    assert r.status_code == 200 and {s["status"] for s in r.json()["service_requests"]} == {"CANCELLED"}
    rev = [e for e in world.repo("ledger").query("org1") if e["type"] == "CANCELLATION"]
    assert sorted(e["amount"] for e in rev) == ["-190000", "-200000"]                           # evento + servicio aceptado
    assert world.repo("events").get(ev["id"])["reserved"] == 0


def test_transport_vehicle_count_is_ceiling(scene):
    world, org, hotel, bus, ev = scene
    acc, veh = setup_catalog(world, org, hotel, bus, ev)
    cli = world.customer("cli1")
    for q, units in ((20, 1), (21, 2), (40, 2), (41, 3)):
        r = world.api("client").post("/client/bookings/quote", headers=cli, json={
            "event_id": ev["id"], "quantity": q, "kind": "ESCOLAR", "transport": {"vehicle_id": veh["id"]}})
        assert r.json()["services"][0]["units"] == units


def test_missing_fx_blocks_cross_currency_package(scene):
    world, org, hotel, bus, ev = scene
    acc, veh = setup_catalog(world, org, hotel, bus, ev)
    world.repo("fx_rates").delete("USD", "2026-12-06")
    cli = world.customer("cli1")
    r = world.api("client").post("/client/bookings/quote", headers=cli, json={
        "event_id": ev["id"], "quantity": 2, "kind": "PAREJA", "lodging": {"accommodation_id": acc["id"], "nights": 1, "units": 1}})
    assert r.status_code == 422 and "no disponible" in r.json()["error"]["message"]
    # una reserva simple en la misma moneda no necesita tasas y sigue funcionando
    assert world.book(cli, ev["id"]).status_code == 201
