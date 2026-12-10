import pytest

from tests.conftest import H, future


def test_create_event_validations_each_with_own_message(world):
    org = world.organizer()
    api = world.api("events")
    base = {"title": "Tour", "category": "Aventura", "date": future(), "country": "Colombia", "city": "Cali",
            "zone": "Pance", "price": "1000", "currency": "COP", "capacity": 5}
    cases = [({"date": "2020-01-01T00:00:00Z"}, "futura"), ({"price": "-5"}, "negativo"),
             ({"capacity": 0}, "capacidad"), ({"capacity": "abc"}, "capacidad"),
             ({"discounts": {"PAREJA": 101}}, "0 y 100"), ({"discounts": {"X": 5}}, "desconocida"),
             ({"currency": "CO"}, "currency")]
    seen = set()
    for over, word in cases:
        r = api.post("/events", json={**base, **over}, headers=org)
        assert r.status_code == 422, (over, r.text)
        assert word in r.json()["error"]["message"].lower()
        seen.add(r.json()["error"]["message"])
    assert len(seen) == 6  # capacidad 0 y "abc" comparten mensaje; el resto tiene el suyo
    assert api.post("/events", json=base, headers=org).status_code == 201


def test_naive_dates_are_utc(world):
    org = world.organizer()
    ev = world.event(org, date=future().replace("Z", ""))
    assert ev["date"].endswith("Z")


def test_only_events_company_can_create(world):
    assert world.api("events").post("/events", json={}, headers=world.lodging()).status_code in (403, 422)
    assert world.api("events").post("/events", json={}, headers=world.customer()).status_code == 403


def test_catalog_search_filters_and_order(world):
    org = world.organizer()
    world.event(org, title="Rafting Rio", category="Aventura", price="200000", city="Cali")
    e2 = world.event(org, title="Cata de cafe", category="Gastronomia", price="50000", city="Medellin", date=future(5))
    world.event(org, title="Caminata", category="Aventura", price="80000", city="Cali", date=future(20))
    api = world.api("events")
    assert api.get("/events").json()["count"] == 3
    assert api.get("/events", params={"category": "Gastronomia"}).json()["items"][0]["id"] == e2["id"]
    assert api.get("/events", params={"q": "CAFÉ"}).json()["count"] == 1          # sin tildes ni mayusculas
    assert api.get("/events", params={"city": "cali"}).json()["count"] == 2
    prices = [i["price"] for i in api.get("/events", params={"order": "price"}).json()["items"]]
    assert prices == ["50000", "80000", "200000"]
    assert api.get("/events", params={"min_price": "60000", "max_price": "100000"}).json()["count"] == 1
    assert api.get("/events", params={"order": "x"}).status_code == 422
    assert api.get("/events", params={"q": "zzzz"}).json() == {"items": [], "count": 0}


def test_detail_unpublish_and_404(world):
    org = world.organizer()
    ev = world.event(org)
    api = world.api("events")
    assert api.get(f"/events/{ev['id']}").json()["company_name"]
    assert api.post(f"/events/{ev['id']}/unpublish", headers=org).status_code == 200
    assert api.post(f"/events/{ev['id']}/unpublish", headers=org).json()["error"]["code"] == "INVALID_STATE"
    assert api.get(f"/events/{ev['id']}").status_code == 404
    assert api.get("/events/nope").status_code == 404
    assert api.get("/events").json()["count"] == 0


def test_other_company_cannot_edit(world):
    ev = world.event(world.organizer("o1"))
    r = world.api("events").put(f"/events/{ev['id']}", json={"title": "Hack"}, headers=world.organizer("o2"))
    assert r.status_code == 403


def test_capacity_cannot_drop_below_reserved_and_raising_promotes_waitlist(world):
    org, a, b = world.organizer(), world.customer("a1"), world.customer("b1")
    ev = world.event(org, capacity=2)
    assert world.book(a, ev["id"], 2, "PAREJA").status_code == 201
    r = world.book(b, ev["id"], 1, waitlist=True)
    assert r.status_code == 202
    api = world.api("events")
    assert api.put(f"/events/{ev['id']}", json={"capacity": 1}, headers=org).status_code == 422
    up = api.put(f"/events/{ev['id']}", json={"capacity": 3}, headers=org).json()
    assert up["reserved"] == 3 and up["remaining"] == 0
    assert world.api("client").get(f"/client/bookings/{r.json()['id']}", headers=b).json()["status"] == "CONFIRMED"
    assert any("lista de espera" in (m["subject"] or "").lower() for m in world.sent_to("b1"))


def test_promo_codes_rules(world):
    org = world.organizer()
    ev = world.event(org)
    api = world.api("events")
    url = f"/events/{ev['id']}/promo-codes"
    assert api.post(url, json={"code": "Fiesta#1", "percent": 10}, headers=org).status_code == 201
    assert api.post(url, json={"code": "fiesta#1", "percent": 10}, headers=org).status_code == 201   # distingue mayusculas
    assert api.post(url, json={"code": "Fiesta#1", "percent": 5}, headers=org).json()["error"]["code"] == "DUPLICATE"
    assert api.post(url, json={"code": " x", "percent": 5}, headers=org).status_code == 422
    assert api.post(url, json={"code": "y", "percent": 150}, headers=org).status_code == 422
    free = api.post(url, json={"code": "GRATIS", "free": True}, headers=org).json()
    assert free["percent"] == 100
    assert len(api.get(url, headers=org).json()["items"]) == 3
    assert api.delete(url, params={"code": "GRATIS"}, headers=org).status_code == 204
    assert api.delete(url, params={"code": "GRATIS"}, headers=org).status_code == 404


def test_attendee_search_by_name_email_document_without_accents(world):
    org = world.organizer()
    cli = world.customer("cli1", name="José Pérez")
    ev = world.event(org)
    world.api("core").put("/core/accounts/me", headers=cli, json={"document_type": "CC", "document_number": "1098765432"})
    assert world.book(cli, ev["id"], 1, document_type="CC", document_number="1098765432").status_code == 201
    world.book(world.customer("cli2", name="Ana Gómez"), ev["id"])
    api = world.api("events")
    url = f"/events/{ev['id']}/bookings"
    assert api.get(url, headers=org).json()["count"] == 2
    for q in ("jose", "PEREZ", "cli1@mail", "1098765", "ER-"):
        res = api.get(url, params={"q": q}, headers=org).json()
        assert res["count"] >= 1, q
    assert api.get(url, params={"q": "jose"}, headers=org).json()["count"] == 1
    assert api.get(url, params={"q": "jose"}, headers=org).json()["total"] == 2
    assert api.get(url, headers=world.organizer("o2")).status_code == 403
    row = api.get(url, params={"q": "jose"}, headers=org).json()["items"][0]
    assert row["document"] == {"type": "CC", "number": "1098765432"}


def test_attendance_flow_and_dashboard_export(world):
    org, cli = world.organizer(), world.customer("cli1")
    ev = world.event(org)
    b = world.book(cli, ev["id"], 1).json()
    api = world.api("events")
    assert api.post(f"/events/{ev['id']}/bookings/{b['id']}/attendance", headers=org).json()["status"] == "COMPLETED"
    assert api.post(f"/events/{ev['id']}/bookings/{b['id']}/attendance", headers=org).status_code == 409
    d = api.get("/events/dashboard", headers=org).json()
    assert d["events"]["total"] == 1 and d["bookings"] == {"COMPLETED": 1} and d["attendees"] == 1
    assert d["sales"] == {"COP": "100000"}
    csv = api.get("/events/export", headers=org)
    assert csv.content.startswith(b"\xef\xbb\xbf") and b"Tour al Pacifico" in csv.content
    assert [e["id"] for e in api.get("/events/mine", headers=org).json()["items"]] == [ev["id"]]


def test_route_precedence_mine_vs_id(world):
    assert world.api("events").get("/events/mine", headers=world.customer()).status_code == 403
