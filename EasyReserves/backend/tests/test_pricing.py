import pytest

from shared.errors import ValidationError
from shared.money import Money, fmt_cop_like
from shared.pricing import PricingService, plan_for, validate_percent

P = PricingService()
U = Money.of(100000, "COP")


@pytest.mark.parametrize("kind,q,pct", [("INDIVIDUAL", 1, 0), ("PAREJA", 2, 5), ("FAMILIAR", 3, 10), ("ESCOLAR", 20, 20)])
def test_modality_discounts(kind, q, pct):
    r = P.event_quote(U, q, kind, None)
    assert r["modality_pct"] == pct and r["total"] == Money.of(100000 * q * (100 - pct) / 100, "COP").text


@pytest.mark.parametrize("kind,q", [("PAREJA", 1), ("PAREJA", 3), ("FAMILIAR", 2), ("ESCOLAR", 19), ("INDIVIDUAL", 0),
                                    ("INDIVIDUAL", 301), ("ZZZ", 1)])
def test_invalid_quantities(kind, q):
    with pytest.raises(ValidationError):
        P.event_quote(U, q, kind, None)


def test_max_300_ok():
    assert P.event_quote(U, 300, "ESCOLAR", None)["quantity"] == 300


def test_event_level_discounts_and_cap():
    r = P.event_quote(U, 3, "FAMILIAR", {"FAMILIAR": 60}, promo_pct=50)
    assert r["event_discount_pct"] == 100 and r["total"] == "0"          # tope 100


def test_free_code_zeroes_whole_package():
    r = P.event_quote(U, 2, "PAREJA", None, 100, lodging=Money.of(50000, "COP"), transport=Money.of(30000, "COP"))
    assert r["total"] == "0" and r["discount_total"] == r["base_total"]


def test_promo_applies_to_services_but_modality_does_not():
    r = P.event_quote(U, 2, "PAREJA", None, 10, lodging=Money.of(100000, "COP"))
    assert r["lodging_discount"] == "10000" and r["event_discount_pct"] == 15


def test_decimal_precision_usd():
    r = P.event_quote(Money.of("19.99", "USD"), 3, "FAMILIAR", None)
    assert r["event_base"] == "59.97" and r["total"] == "53.97"


@pytest.mark.parametrize("v", [-1, 101, "x", 5.5])
def test_percent_range(v):
    with pytest.raises(ValidationError):
        validate_percent(v)


def test_money_rejects_mixed_currencies_and_formats():
    with pytest.raises(ValidationError):
        Money.of(1, "USD") + Money.of(1, "COP")
    assert fmt_cop_like("360000", "COP") == "COP 360.000"


def test_plan_polymorphism():
    assert plan_for("pareja").label == "Pareja"
