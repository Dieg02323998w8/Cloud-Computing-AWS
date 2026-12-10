import concurrent.futures as cf

import pytest

from tests.conftest import H


@pytest.fixture
def setup(world):
    org = world.organizer()
    ev = world.event(org, capacity=5)
    return world, org, ev


def test_booking_flow_totals_ledger_notifications(setup):
    world, org, ev = setup
    cli = world.customer("cli1")
    r = world.book(cli, ev["id"], 4, "FAMILIAR")
    assert r.status_code == 201, r.text
    b = r.json()
    assert b["ticket_code"].startswith("ER-") and len(b["ticket_code"]) == 13
    assert b["total"] == "360000" and b["status"] == "CONFIRMED" and b["breakdown"]["modality_pct"] == 10
    assert world.repo("events").get(ev["id"])["reserved"] == 4
    sale = world.api("core").get("/core/ledger", headers=org).json()["entries"][0]
    assert sale["type"] == "SALE" and sale["amount"] == "360000" and sale["booking_id"] == b["id"]
    # tres avisos: cliente, empresa y ADMIN, cada uno una sola vez
    sent = [m for m in world.published if "Reserva confirmada" in (m["subject"] or "") or "Nueva reserva" in (m["subject"] or "")]
    assert sorted(m["recipient_id"] for m in sent) == sorted(["cli1", "org1", "ADMIN"])
    cust = world.sent_to("cli1")[0]["message"]
    assert "Tour al Pacifico" in cust and "COP 360.000" in cust and b["ticket_code"] in cust and "Familiar" in cust


def test_idempotency_same_key_same_booking(setup):
    world, _, ev = setup
    cli = world.customer("cli1")
    a = world.book(cli, ev["id"], 2, "PAREJA", key="k-1")
    b = world.book(cli, ev["id"], 2, "PAREJA", key="k-1")
    assert a.status_code == 201 and b.status_code == 200 and a.json()["id"] == b.json()["id"]
    assert world.repo("events").get(ev["id"])["reserved"] == 2
    assert len(world.repo("bookings").scan()) == 1


def test_last_seat_race_only_one_wins(setup):
    world, org, _ = setup
    ev = world.event(org, capacity=1, title="Ultimo cupo")
    users = [world.customer(f"u{i}") for i in range(6)]
    with cf.ThreadPoolExecutor(6) as pool:
        res = list(pool.map(lambda h: world.book(h, ev["id"]).status_code, users))
    assert sorted(res) == [201, 409, 409, 409, 409, 409]
    e = world.repo("events").get(ev["id"])
    assert e["reserved"] == 1 <= e["capacity"]


def test_capacity_exceeded_409_and_waitlist_202(setup):
    world, org, ev = setup
    a, b = world.customer("a1"), world.customer("b1")
    assert world.book(a, ev["id"], 5, "ESCOLAR").status_code == 422        # escolar exige 20
    assert world.book(a, ev["id"], 4, "FAMILIAR").status_code == 201
    r = world.book(b, ev["id"], 3, "FAMILIAR")
    assert r.status_code == 409 and r.json()["error"]["code"] == "CAPACITY_EXCEEDED"
    w = world.book(b, ev["id"], 3, "FAMILIAR", waitlist=True)
    assert w.status_code == 202 and w.json()["status"] == "WAITLIST" and w.json()["waitlist_position"] == 1
    assert world.repo("events").get(ev["id"])["reserved"] == 4              # la cola no toca reserved
    assert not any(e["booking_id"] == w.json()["id"] for e in world.repo("ledger").query("org1") if "booking_id" in e)


def test_cancel_releases_reverses_and_promotes_in_order_skipping_misfits(setup):
    world, org, ev = setup
    a, b, c, d = (world.customer(x) for x in ("a1", "b1", "c1", "d1"))
    first = world.book(a, ev["id"], 5, "FAMILIAR").json()
    big = world.book(b, ev["id"], 4, "FAMILIAR", waitlist=True).json()      # no cabe tras liberar 1... (primero en la cola)
    small = world.book(c, ev["id"], 1, waitlist=True).json()
    other = world.book(d, ev["id"], 1, waitlist=True).json()
    assert [x["waitlist_position"] for x in (big, small, other)] == [1, 2, 3]
    # al cancelar se liberan 5: entra "big" (4) y luego "small" (1); "other" queda esperando
    r = world.api("client").post(f"/client/bookings/{first['id']}/cancel", headers=a)
    assert r.status_code == 200 and r.json()["status"] == "CANCELLED"
    st = {x["id"]: world.api("client").get(f"/client/bookings/{x['id']}", headers=h).json()["status"]
          for x, h in ((big, b), (small, c), (other, d))}
    assert st == {big["id"]: "CONFIRMED", small["id"]: "CONFIRMED", other["id"]: "WAITLIST"}
    assert world.repo("events").get(ev["id"])["reserved"] == 5
    types = [e["type"] for e in world.repo("ledger").query("org1")]
    assert types.count("CANCELLATION") == 1 and types.count("SALE") == 3
    rev = [e for e in world.repo("ledger").query("org1") if e["type"] == "CANCELLATION"][0]
    assert rev["amount"] == "-450000"                                         # 5 x 100000 con 10% familiar
    assert any("cancelada" in (m["subject"] or "").lower() for m in world.sent_to("a1") + world.sent_to("org1"))
    assert any("lista de espera" in (m["subject"] or "").lower() for m in world.sent_to("b1"))


def test_waitlist_misfit_keeps_its_place(setup):
    world, org, ev = setup
    a, b, c = world.customer("a1"), world.customer("b1"), world.customer("c1")
    hold = world.book(a, ev["id"], 3, "FAMILIAR").json()
    other = world.book(a, ev["id"], 2, "PAREJA", key="x").json()
    big = world.book(b, ev["id"], 4, "FAMILIAR", waitlist=True).json()
    small = world.book(c, ev["id"], 1, waitlist=True).json()
    world.api("client").post(f"/client/bookings/{other['id']}/cancel", headers=a)   # libera 2
    get = lambda x, h: world.api("client").get(f"/client/bookings/{x['id']}", headers=h).json()
    assert get(big, b)["status"] == "WAITLIST" and get(big, b)["waitlist_position"] == 1   # no cabe: conserva su lugar
    assert get(small, c)["status"] == "CONFIRMED"


def test_leave_waitlist_and_only_owner_cancels(setup):
    world, org, ev = setup
    a, b = world.customer("a1"), world.customer("b1")
    full = world.book(a, ev["id"], 5, "FAMILIAR").json()
    w = world.book(b, ev["id"], 1, waitlist=True).json()
    assert world.api("client").post(f"/client/bookings/{full['id']}/cancel", headers=b).status_code == 403
    assert world.api("client").post(f"/client/bookings/{w['id']}/cancel", headers=b).json()["status"] == "CANCELLED"
    assert world.repo("events").get(ev["id"])["reserved"] == 5
    assert world.api("client").post(f"/client/bookings/{w['id']}/cancel", headers=b).status_code == 409


def test_reserved_never_negative_and_cannot_cancel_twice(setup):
    world, _, ev = setup
    a = world.customer("a1")
    b = world.book(a, ev["id"]).json()
    assert world.api("client").post(f"/client/bookings/{b['id']}/cancel", headers=a).status_code == 200
    assert world.api("client").post(f"/client/bookings/{b['id']}/cancel", headers=a).status_code == 409
    assert world.repo("events").get(ev["id"])["reserved"] == 0


def test_promo_validation_free_and_exact(setup):
    world, org, ev = setup
    world.api("events").post(f"/events/{ev['id']}/promo-codes", json={"code": "Fiesta#1", "percent": 20}, headers=org)
    world.api("events").post(f"/events/{ev['id']}/promo-codes", json={"code": "FREE", "free": True}, headers=org)
    cli, api = world.customer("cli1"), world.api("client")
    ok = api.post("/client/promo/validate", headers=cli, json={"event_id": ev["id"], "code": "Fiesta#1", "quantity": 2, "kind": "PAREJA"})
    assert ok.json()["preview"]["event_discount_pct"] == 25 and ok.json()["preview"]["total"] == "150000"
    for bad in ("fiesta#1", "Fiesta#1 ", "nope"):
        r = api.post("/client/promo/validate", headers=cli, json={"event_id": ev["id"], "code": bad})
        assert r.status_code == 422 and r.json()["error"]["code"] == "PROMO_INVALID"
    b = world.book(cli, ev["id"], 2, "PAREJA", promo_code="FREE").json()
    assert b["total"] == "0" and b["promo_code"] == "FREE"
    assert world.repo("promo_codes").get(ev["id"], "FREE")["uses"] == 1
    other = world.event(org, title="Otro")
    assert world.book(cli, other["id"], promo_code="FREE").json()["error"]["code"] == "PROMO_INVALID"


def test_only_clients_book_and_event_must_be_published(setup):
    world, org, ev = setup
    assert world.book(org, ev["id"]).status_code == 403
    assert world.book({"x-test-user": "ghost", "x-test-groups": "CLIENT"}, ev["id"]).status_code == 403   # sin perfil
    world.api("events").post(f"/events/{ev['id']}/unpublish", headers=org)
    assert world.book(world.customer("c1"), ev["id"]).status_code == 404


def test_document_is_encrypted_and_ticket_hides_it(setup):
    world, org, ev = setup
    cli = world.customer("cli1")
    b = world.book(cli, ev["id"], document_type="CC", document_number="55667788").json()
    assert "55667788" not in str(world.repo("customer_documents").get("cli1"))
    t = world.api("client").get(f"/client/bookings/{b['id']}/ticket", headers=cli).json()
    assert "55667788" not in str(t) and t["event"] == "Tour al Pacifico" and t["company"]
    assert world.api("client").get(f"/client/bookings/{b['id']}/ticket", headers=world.customer("c2")).status_code == 403
    assert world.book(cli, ev["id"], document_type="CC").status_code == 422


def test_history_filters(setup):
    world, org, ev = setup
    cli = world.customer("cli1")
    a = world.book(cli, ev["id"]).json()
    world.book(cli, ev["id"], 2, "PAREJA")
    world.api("client").post(f"/client/bookings/{a['id']}/cancel", headers=cli)
    api = world.api("client")
    assert api.get("/client/bookings", headers=cli).json()["count"] == 2
    assert api.get("/client/bookings", params={"status": "CANCELLED"}, headers=cli).json()["count"] == 1
    assert api.get("/client/bookings", params={"q": "PACIFICO"}, headers=cli).json()["count"] == 2


def test_sns_failure_does_not_roll_back(setup):
    world, org, ev = setup
    cli = world.customer("cli1")
    world.env["SNS_TOPIC_ARN"] = world.topic + "-missing"
    world._apps.pop("client", None)
    r = world.book(cli, ev["id"])
    assert r.status_code == 201
    assert world.repo("events").get(ev["id"])["reserved"] == 1
    world.env["SNS_TOPIC_ARN"] = world.topic


def test_favorites_recommendations_home_popular(world):
    org = world.organizer()
    adv1 = world.event(org, title="Rafting", category="Aventura", city="Cali")
    world.event(org, title="Kayak", category="Aventura", city="Cali", date=future_days(3))
    world.event(org, title="Cata", category="Gastronomia", city="Medellin", date=future_days(4))
    world.event(org, title="Cine", category="Cultura", city="Bogota", date=future_days(6))
    cli = world.customer("cli1")                          # vive en Cali
    api = world.api("client")
    assert api.put("/client/favorites", headers=cli, json={"event_id": adv1["id"]}).status_code == 200
    assert [e["title"] for e in api.get("/client/favorites", headers=cli).json()["items"]] == ["Rafting"]
    assert api.delete("/client/favorites", params={"event_id": adv1["id"]}, headers=cli).status_code == 204
    assert api.get("/client/favorites", headers=cli).json()["items"] == []
    assert api.put("/client/favorites", headers=cli, json={"event_id": "nope"}).status_code == 404
    world.book(cli, adv1["id"])
    recs = api.get("/client/recommendations", headers=cli).json()["items"]
    titles = [r["title"] for r in recs]
    assert "Rafting" not in titles                                         # ya reservado
    assert recs[0]["title"] == "Kayak" and recs[0]["score"] == 7           # categoria x4 + ciudad x3
    assert {r["title"]: r["score"] for r in recs}["Cata"] == 0
    assert [r["title"] for r in api.get("/client/recommendations", params={"category": "cultura"}, headers=cli).json()["items"]] == ["Cine"]
    home = api.get("/client/home", headers=cli).json()
    assert home["greeting"] == "Hola, Cli1" and home["summary"]["bookings"] == {"CONFIRMED": 1} and home["upcoming"]
    pop = api.get("/client/popular-places", headers=cli).json()["items"]
    assert pop[0] == {"city": "Cali", "country": "Colombia", "events": 2, "reservations": 1}


def test_max_ten_recommendations(world):
    org = world.organizer()
    for i in range(13):
        world.event(org, title=f"Evento {i}", date=future_days(i + 1))
    assert len(world.api("client").get("/client/recommendations", headers=world.customer("c1")).json()["items"]) == 10


def future_days(n):
    from tests.conftest import future
    return future(n)
