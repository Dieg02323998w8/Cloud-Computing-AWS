from fastapi.testclient import TestClient

import local


def test_local_gateway_end_to_end(world):
    resources = {"clients": world.clients, "pool": world.pool, "env": world.env, "topic": world.topic, "key": world.key}
    c = TestClient(local.build_gateway(resources), raise_server_exceptions=False)
    assert "local" in c.get("/config.js").text
    assert c.post("/local-auth/signup", json={"email": "a@b.co", "password": "corta"}).status_code == 422
    assert c.post("/local-auth/signup", json={"email": "a@b.co", "password": "ClaveSegura123"}).status_code == 200
    assert c.post("/local-auth/signup", json={"email": "a@b.co", "password": "ClaveSegura123"}).status_code == 409
    assert c.post("/local-auth/login", json={"email": "a@b.co", "password": "ClaveSegura123"}).status_code == 401   # sin confirmar
    assert c.post("/local-auth/confirm", json={"email": "a@b.co", "code": "000000"}).status_code == 400
    assert c.post("/local-auth/confirm", json={"email": "a@b.co", "code": local.CONFIRM_CODE}).status_code == 200
    tok = c.post("/local-auth/login", json={"email": "a@b.co", "password": "ClaveSegura123"}).json()
    h = {"Authorization": f"Bearer {tok['id_token']}"}
    assert c.get("/core/accounts/me", headers=h).status_code == 404            # aun sin perfil
    r = c.post("/core/accounts", headers=h, json={"role": "CLIENT", "name": "Ana", "country": "Colombia", "city": "Cali"})
    assert r.status_code == 201
    tok2 = c.post("/local-auth/refresh", json={"refresh_token": tok["refresh_token"]}).json()
    me = c.get("/core/accounts/me", headers={"Authorization": f"Bearer {tok2['id_token']}"})
    assert me.json()["email"] == "a@b.co"
    assert c.get("/client/home", headers=h).status_code == 200                 # el grupo ya viaja en el token renovado
    assert c.get("/events").json()["count"] == 0
    assert c.get("/client/home").status_code == 401
    # no se puede falsificar identidad con cabeceras x-test-* desde fuera
    assert c.get("/client/home", headers={"x-test-user": "x", "x-test-groups": "CLIENT"}).status_code == 401
