"""Objeto de valor Money: Decimal + ISO 4217. Nunca float para dinero."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from .errors import ValidationError

# Monedas que se manejan sin decimales en la practica (COP incluido, como en los ejemplos del diseno).
ZERO_DECIMAL = {"COP", "JPY", "KRW", "CLP", "PYG", "VND", "ISK", "UGX"}


def dec(value) -> Decimal:
    """Convierte a Decimal sin pasar por float."""
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValidationError("Importe no valido") from exc


def places(currency: str) -> Decimal:
    return Decimal(1) if currency in ZERO_DECIMAL else Decimal("0.01")


def quantize(value: Decimal, currency: str) -> Decimal:
    return dec(value).quantize(places(currency), rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Money:
    amount: Decimal
    currency: str

    @staticmethod
    def of(amount, currency: str) -> "Money":
        currency = (currency or "").upper()
        if len(currency) != 3 or not currency.isalpha():
            raise ValidationError("Moneda no valida (ISO 4217)")
        return Money(quantize(dec(amount), currency), currency)

    def _same(self, other: "Money") -> None:
        if other.currency != self.currency:
            raise ValidationError("No se pueden operar monedas distintas")

    def __add__(self, other: "Money") -> "Money":
        self._same(other)
        return Money(self.amount + other.amount, self.currency)

    def __sub__(self, other: "Money") -> "Money":
        self._same(other)
        return Money(self.amount - other.amount, self.currency)

    def times(self, factor) -> "Money":
        return Money(quantize(self.amount * dec(factor), self.currency), self.currency)

    def pct(self, percent) -> "Money":
        return Money(quantize(self.amount * dec(percent) / Decimal(100), self.currency), self.currency)

    def is_negative(self) -> bool:
        return self.amount < 0

    def __str__(self) -> str:
        return format(self.amount, "f")

    @property
    def text(self) -> str:
        return format(quantize(self.amount, self.currency), "f")


def money_text(amount, currency: str) -> str:
    return Money.of(amount, currency).text


def fmt_cop_like(amount, currency: str) -> str:
    """Formato legible para correos: COP 360.000 / USD 12.50."""
    value = quantize(dec(amount), currency)
    if currency in ZERO_DECIMAL:
        return f"{currency} {int(value):,}".replace(",", ".")
    return f"{currency} {value:,.2f}"
