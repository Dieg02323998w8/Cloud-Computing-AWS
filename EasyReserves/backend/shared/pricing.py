"""Modalidades (estrategia/polimorfismo) y calculo de precios."""
from __future__ import annotations

from abc import ABC, abstractmethod
from decimal import Decimal

from .errors import ValidationError
from .money import Money, dec

MAX_PARTICIPANTS = 300


class PlanPolicy(ABC):
    kind: str
    label: str
    minimum: int
    default_discount: int

    @abstractmethod
    def validate(self, quantity: int) -> None: ...

    def _range(self, quantity: int) -> None:
        if not isinstance(quantity, int) or not 1 <= quantity <= MAX_PARTICIPANTS:
            raise ValidationError(f"La cantidad debe estar entre 1 y {MAX_PARTICIPANTS}")


class IndividualPlan(PlanPolicy):
    kind, label, minimum, default_discount = "INDIVIDUAL", "Individual", 1, 0

    def validate(self, quantity):
        self._range(quantity)


class CouplePlan(PlanPolicy):
    kind, label, minimum, default_discount = "PAREJA", "Pareja", 2, 5

    def validate(self, quantity):
        self._range(quantity)
        if quantity != 2:
            raise ValidationError("El plan Pareja es unicamente para 2 participantes")


class FamilyPlan(PlanPolicy):
    kind, label, minimum, default_discount = "FAMILIAR", "Familiar", 3, 10

    def validate(self, quantity):
        self._range(quantity)
        if quantity < 3:
            raise ValidationError("El plan Familiar requiere minimo 3 participantes")


class SchoolPlan(PlanPolicy):
    kind, label, minimum, default_discount = "ESCOLAR", "Escolar", 20, 20

    def validate(self, quantity):
        self._range(quantity)
        if quantity < 20:
            raise ValidationError("El plan Escolar requiere minimo 20 participantes")


PLANS: dict[str, PlanPolicy] = {p.kind: p for p in (IndividualPlan(), CouplePlan(), FamilyPlan(), SchoolPlan())}


def plan_for(kind: str) -> PlanPolicy:
    plan = PLANS.get((kind or "").upper())
    if not plan:
        raise ValidationError("Modalidad no valida")
    return plan


def default_discounts() -> dict[str, int]:
    return {k: p.default_discount for k, p in PLANS.items()}


def validate_percent(value, field: str = "descuento") -> int:
    try:
        pct = Decimal(str(value))
    except Exception as exc:
        raise ValidationError(f"El {field} debe ser un numero entre 0 y 100") from exc
    if pct < 0 or pct > 100 or pct != pct.to_integral_value():
        raise ValidationError(f"El {field} debe ser un entero entre 0 y 100")
    return int(pct)


class PricingService:
    """base, descuento por modalidad, descuento por codigo y total, con tope de 100%.

    La modalidad aplica al evento; el codigo se suma a la modalidad (tope 100) y tambien
    rebaja hospedaje y transporte. Con codigo de 100% todo el paquete queda en cero.
    """

    def event_quote(self, unit_price: Money, quantity: int, kind: str, discounts: dict | None,
                    promo_pct: int = 0, lodging: Money | None = None, transport: Money | None = None) -> dict:
        plan = plan_for(kind)
        plan.validate(quantity)
        cur = unit_price.currency
        modality = int((discounts or {}).get(plan.kind, plan.default_discount))
        event_pct = min(100, modality + promo_pct)
        event_base = unit_price.times(quantity)
        event_discount = event_base.pct(event_pct)
        zero = Money.of(0, cur)
        lodging, transport = lodging or zero, transport or zero
        lodging_discount, transport_discount = lodging.pct(promo_pct), transport.pct(promo_pct)
        total = (event_base - event_discount) + (lodging - lodging_discount) + (transport - transport_discount)
        discount_total = event_discount + lodging_discount + transport_discount
        return {
            "currency": cur, "kind": plan.kind, "quantity": quantity,
            "unit_price": unit_price.text, "event_base": event_base.text,
            "modality_pct": modality, "promo_pct": promo_pct, "event_discount_pct": event_pct,
            "event_discount": event_discount.text, "event_total": (event_base - event_discount).text,
            "lodging_base": lodging.text, "lodging_discount": lodging_discount.text,
            "transport_base": transport.text, "transport_discount": transport_discount.text,
            "discount_total": discount_total.text, "total": total.text,
            "base_total": (event_base + lodging + transport).text,
        }
