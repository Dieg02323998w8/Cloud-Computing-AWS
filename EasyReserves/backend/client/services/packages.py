"""Paquete integral: opciones de proveedores vinculados y calculo de hospedaje y transporte."""
from __future__ import annotations

import math
from decimal import Decimal

from shared.errors import NotFoundError, ValidationError
from shared.money import Money, dec
from shared.users_util import base_currency


class PackageService:
    def __init__(self, container):
        self.c = container

    def accepted_providers(self, event: dict) -> dict[str, dict]:
        links = self.c.repo("links").by_requester(event["company_id"])
        return {l["provider_company_id"]: l for l in links
                if l["event_id"] == event["id"] and l["status"] == "ACCEPTED"}

    def options(self, event: dict) -> dict:
        c = self.c
        out = {"lodging": [], "transport": []}
        for pid, link in self.accepted_providers(event).items():
            provider = c.repo("users").get(pid) or {}
            if link["provider_type"] == "LODGING":
                for a in c.repo("accommodations").by_company(pid):
                    if a["status"] == "PUBLISHED" and a.get("city_zone") == event.get("city_zone"):
                        out["lodging"].append({**self._acc(a), "provider_id": pid, "provider_name": provider.get("name")})
            else:
                for v in c.repo("vehicles").by_company(pid):
                    if v.get("available", True):
                        out["transport"].append({**self._veh(v), "provider_id": pid, "provider_name": provider.get("name")})
        return out

    @staticmethod
    def _acc(a: dict) -> dict:
        return {k: a.get(k) for k in ("id", "name", "photos", "rate", "currency", "capacity", "services", "zone")}

    @staticmethod
    def _veh(v: dict) -> dict:
        return {k: v.get(k) for k in ("id", "type", "capacity", "rate", "currency")}

    def resolve(self, event: dict, organizer: dict, quantity: int, lodging, transport, snapshot_fn) -> list[dict]:
        """Devuelve lineas de servicio con importes originales y convertidos a la moneda base del organizador."""
        c = self.c
        pkg = base_currency(organizer)
        accepted = self.accepted_providers(event)
        specs = []
        if lodging:
            a = c.repo("accommodations").get(lodging.accommodation_id)
            if not a or a["status"] != "PUBLISHED":
                raise NotFoundError("Alojamiento no disponible")
            if a["company_id"] not in accepted:
                raise ValidationError("El alojamiento no pertenece a un proveedor vinculado y aceptado")
            if a.get("city_zone") != event.get("city_zone"):
                raise ValidationError("El alojamiento no es de la ciudad y zona del evento")
            if lodging.units * int(a.get("capacity", 1)) < quantity:
                raise ValidationError("El hospedaje elegido no alcanza para todos los participantes")
            amount = Money.of(a["rate"], a["currency"]).times(lodging.nights * lodging.units)
            specs.append({"kind": "LODGING", "item_id": a["id"], "item_name": a["name"], "provider": a["company_id"],
                          "nights": lodging.nights, "units": lodging.units, "amount": amount})
        if transport:
            v = c.repo("vehicles").get(transport.vehicle_id)
            if not v or not v.get("available", True):
                raise NotFoundError("Vehiculo no disponible")
            if v["company_id"] not in accepted:
                raise ValidationError("El vehiculo no pertenece a un proveedor vinculado y aceptado")
            units = math.ceil(quantity / int(v["capacity"]))  # servicios necesarios por capacidad del vehiculo
            amount = Money.of(v["rate"], v["currency"]).times(units)
            specs.append({"kind": "TRANSPORT", "item_id": v["id"], "item_name": v["type"], "provider": v["company_id"],
                          "units": units, "amount": amount})
        if not specs:
            return []
        snap = snapshot_fn([pkg, event["currency"]] + [s["amount"].currency for s in specs])
        for s in specs:
            pkg_amount, rate = self.c.fx.convert(s["amount"], pkg, snap)
            if pkg_amount is None:
                raise ValidationError(f"Conversion no disponible de {s['amount'].currency} a {pkg}")
            s.update(package_amount=pkg_amount, rate=rate, snapshot=snap)
        return specs
