"""Verificador estatico de Terraform (complemento de fmt/validate, que corren en CI con los proveedores reales).

Comprueba, sin proveedores: variables requeridas, argumentos desconocidos, salidas inexistentes, referencias
var./local./recursos sin declarar, y que Terraform use las mismas tablas y permisos que el backend.
"""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
INFRA = ROOT / "infrastructure"
MODULES = INFRA / "modules"
META = {"source", "for_each", "count", "depends_on", "providers", "version"}


def block_body(text: str, start: int) -> str:
    depth, i = 0, text.index("{", start)
    begin = i
    while i < len(text):
        depth += text[i] == "{"
        depth -= text[i] == "}"
        if depth == 0:
            return text[begin + 1:i]
        i += 1
    raise AssertionError("llaves sin cerrar")


def strip_comments(text: str) -> str:
    return re.sub(r"(?m)^\s*(#|//).*$", "", text)


def read_dir(path: Path) -> str:
    return strip_comments("\n".join(p.read_text(encoding="utf-8") for p in sorted(path.glob("*.tf"))))


def declared(text: str):
    variables = {}
    for m in re.finditer(r'(?m)^variable "(\w+)"', text):
        variables[m.group(1)] = "default" in re.sub(r"\{[^{}]*\}", "", block_body(text, m.start()))  # tiene valor por defecto
    outputs = set(re.findall(r'(?m)^output "(\w+)"', text))
    resources = {(m.group(1), m.group(2)) for m in re.finditer(r'(?m)^resource "(\w+)" "(\w+)"', text)}
    datas = {(m.group(1), m.group(2)) for m in re.finditer(r'(?m)^data "(\w+)" "(\w+)"', text)}
    modules = set(re.findall(r'(?m)^module "(\w+)"', text))
    local_names = set()
    for m in re.finditer(r"(?m)^locals \{", text):
        body = block_body(text, m.start())
        local_names |= set(re.findall(r"(?m)^  (\w+)\s*=", body))
    return variables, outputs, resources, datas, modules, local_names


def required_vars(text):
    """Variables sin 'default' (se detecta por el texto del bloque)."""
    out = set()
    for m in re.finditer(r'(?m)^variable "(\w+)"', text):
        if not re.search(r"(?m)^  default\s*=", block_body(text, m.start())):
            out.add(m.group(1))
    return out


MODULE_DIRS = sorted(p for p in MODULES.iterdir() if p.is_dir())


@pytest.mark.parametrize("mod", MODULE_DIRS, ids=lambda p: p.name)
def test_module_internal_references_resolve(mod):
    text = read_dir(mod)
    variables, outputs, resources, datas, _, local_names = declared(text)
    for name in set(re.findall(r"\bvar\.(\w+)", text)):
        assert name in variables, f"{mod.name}: var.{name} sin declarar"
    for name in set(re.findall(r"\blocal\.(\w+)", text)):
        assert name in local_names, f"{mod.name}: local.{name} sin definir"
    for m in re.finditer(r"(?<![\w\"/.$])(?<!data\.)(aws_\w+|archive_file)\.(\w+)\b", text):
        key = (m.group(1), m.group(2))
        assert key in resources, f"{mod.name}: recurso {key[0]}.{key[1]} sin declarar"
    for m in re.finditer(r"\bdata\.(\w+)\.(\w+)", text):
        assert (m.group(1), m.group(2)) in datas, f"{mod.name}: data.{m.group(1)}.{m.group(2)} sin declarar"
    assert outputs, f"{mod.name}: sin salidas"


def test_root_module_calls_match_module_interfaces():
    text = read_dir(INFRA)
    _, _, _, _, calls, _ = declared(text)
    expected = {p.name for p in MODULE_DIRS}
    assert calls == expected, f"modulos sin usar o inexistentes: {calls ^ expected}"
    for m in re.finditer(r'(?m)^module "(\w+)"', text):
        name, body = m.group(1), block_body(text, m.start())
        mtext = read_dir(MODULES / re.search(r'source\s*=\s*"\./modules/(\w+)"', body).group(1))
        mvars, *_ = declared(mtext)
        args = set(re.findall(r"(?m)^  (\w+)\s*=", body)) - META
        assert args <= set(mvars), f"{name}: argumentos desconocidos {args - set(mvars)}"
        missing = required_vars(mtext) - args
        assert not missing, f"{name}: faltan variables requeridas {missing}"


def test_root_references_to_module_outputs_exist():
    text = read_dir(INFRA)
    for mod, out in set(re.findall(r"\bmodule\.(\w+)\.(\w+)", text)):
        assert (MODULES / mod).exists(), f"module.{mod} no existe"
        assert out in declared(read_dir(MODULES / mod))[1], f"module.{mod}.{out} no es una salida"
    variables, _, resources, datas, _, local_names = declared(text)
    for name in set(re.findall(r"\bvar\.(\w+)", text)):
        assert name in variables, f"var.{name} sin declarar en la raiz"
    for name in set(re.findall(r"\blocal\.(\w+)", text)):
        assert name in local_names, f"local.{name} sin definir en la raiz"
    for res, name in set(re.findall(r"(?<![\w.])(aws_\w+)\.(\w+)", text)):
        assert (res, name) in resources, f"{res}.{name} sin declarar"


def test_terraform_uses_the_backend_sources_of_truth():
    text = read_dir(INFRA)
    assert 'file("${path.root}/../backend/shared/tables.json")' in text
    assert 'file("${path.root}/../backend/shared/permissions.json")' in text
    tables = json.loads((ROOT / "backend/shared/tables.json").read_text())
    perms = json.loads((ROOT / "backend/shared/permissions.json").read_text())
    service_names = set(re.findall(r'(?m)^    (\w+)\s*=\s*\{ prefix = "/(\w+)"', text))
    assert {s for s, _ in service_names} == {"core", "client", "events", "lodging", "transport"}
    for table, grants in perms["tables"].items():
        assert table in tables and set(grants) <= {s for s, _ in service_names}
    for t in tables.values():  # todos los atributos definidos se usan como clave (si no, DynamoDB lo rechaza)
        keys = {t["hash"], t.get("range")} | {k for g in t.get("gsis", {}).values() for k in (g["hash"], g.get("range"))}
        assert set(t["attrs"]) == keys - {None}


def test_lambda_handlers_exist_for_every_service():
    for s in ("core", "client", "events", "lodging", "transport"):
        assert "def handler" in (ROOT / "backend" / s / "handler.py").read_text() or "handler =" in (ROOT / "backend" / s / "handler.py").read_text()


def test_security_baselines():
    text = read_dir(INFRA) + "".join(read_dir(p) for p in MODULE_DIRS)
    assert 'architectures    = [var.architecture]' in text
    for token in ("block_public_acls       = true", "strict_transport_security", "frame_option = \"DENY\"",
                  "content_security_policy", "enable_key_rotation", "point_in_time_recovery",
                  "origin_access_control", "authorization_type = \"JWT\""):
        assert token in text, token
    assert "write_attributes = [\"email\", \"name\"]" in text           # custom:company_* no editables por el usuario
    assert 'filter_policy = jsonencode({ recipient_id = ["ADMIN"] })' in text
    assert "Principal" not in text and "AdministratorAccess" not in text


def test_every_public_route_has_matching_backend_route(world):
    """Las rutas publicas de API Gateway deben existir en FastAPI y las privadas no pueden quedar publicas."""
    text = read_dir(INFRA)
    routes = re.findall(r'route = "(GET [^"]+)", service = "(\w+)"', text)
    pub = {(m, s) for m, s in routes}
    assert ("GET /events/{event_id}", "events") in pub
    spec = world.api("events").get("/openapi.json").json()["paths"]
    assert "/events/{event_id}" in spec and "/events/mine" in spec
    literal = re.search(r'for p in \[([^\]]+)\]', text).group(1)
    for p in re.findall(r'"(\w+)"', literal):
        assert f"/events/{p}" in spec, p
