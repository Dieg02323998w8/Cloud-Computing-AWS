"""Libro contable por empresa: solo inserciones; las correcciones son asientos de reverso."""
from __future__ import annotations

import csv
import io
from decimal import Decimal
from uuid import uuid4

from .errors import ValidationError
from .fx import convert
from .money import Money, dec, quantize
from .text import now_iso

INCOME_TYPES = {"SALE", "SERVICE_INCOME", "MANUAL_INCOME"}
OUTGO_TYPES = {"CANCELLATION", "SERVICE_EXPENSE", "MANUAL_EXPENSE"}
ALL_TYPES = INCOME_TYPES | OUTGO_TYPES

CSV_HEADERS = ["Fecha", "Tipo", "Importe", "Moneda", "Equivalencia", "Moneda base", "Tasa", "Reserva",
               "Codigo usado", "Descuento modalidad %", "Descuento codigo %", "Descuento total", "Nota"]


class AccountingService:
    def __init__(self, container):
        self.c = container

    def build(self, company_id: str, entry_type: str, amount: Money, *, base_currency: str,
              snapshot: dict | None, booking_id: str | None = None, promo_code: str | None = None,
              breakdown: dict | None = None, note: str | None = None, ref: str | None = None) -> dict:
        """El importe se recibe en positivo; el signo lo fija el tipo de asiento."""
        if entry_type not in ALL_TYPES:
            raise ValidationError("Tipo de asiento no valido")
        sign = Decimal(1) if entry_type in INCOME_TYPES else Decimal(-1)
        signed = Money(amount.amount * sign, amount.currency)
        eq, rate = (signed, Decimal(1)) if signed.currency == base_currency else convert(signed, base_currency, snapshot)
        ts, entry_id = now_iso(), uuid4().hex[:12]
        entry = {"company_id": company_id, "sk": f"{ts}#{entry_id}", "id": entry_id, "ts": ts, "type": entry_type,
                 "amount": signed.text, "currency": signed.currency, "base_currency": base_currency,
                 "equivalent": eq.text if eq else None, "rate": format(rate, "f") if rate else None,
                 "conversion_available": eq is not None, "booking_id": booking_id, "promo_code": promo_code,
                 "ref": ref, "note": note, "breakdown": breakdown or None,
                 "fx_date": (snapshot or {}).get("date")}
        return {k: v for k, v in entry.items() if v is not None}

    def put_op(self, entry: dict) -> dict:
        return self.c.repo("ledger").t_put(entry)

    def record(self, entry: dict) -> dict:
        return self.c.repo("ledger").put(entry)

    def manual(self, company_id: str, base_currency: str, kind: str, amount, currency: str, note: str) -> dict:
        kind = (kind or "").upper()
        if kind not in ("INCOME", "EXPENSE"):
            raise ValidationError("El movimiento debe ser INCOME o EXPENSE")
        money = Money.of(amount, currency or base_currency)
        if money.amount <= 0:
            raise ValidationError("El importe debe ser mayor que cero")
        snapshot = self.c.fx.snapshot([money.currency, base_currency])
        entry = self.build(company_id, f"MANUAL_{kind}", money, base_currency=base_currency,
                           snapshot=snapshot, note=(note or "")[:200])
        return self.record(entry)

    def list(self, company_id: str, since: str | None = None, until: str | None = None,
             entry_type: str | None = None, limit: int = 500) -> list[dict]:
        rng = None
        if since and until:
            rng = ("between", since, until + "~")
        elif since:
            rng = ("gte", since)
        elif until:
            rng = ("lte", until + "~")
        items = self.c.repo("ledger").query(company_id, range_cond=rng, forward=False)
        if entry_type:
            items = [i for i in items if i["type"] == entry_type]
        return items[:limit]

    def summary(self, entries: list[dict], base_currency: str) -> dict:
        total = Decimal(0)
        unconverted = 0
        by_type: dict[str, Decimal] = {}
        for e in entries:
            if e.get("equivalent") is None:
                unconverted += 1
                continue
            value = dec(e["equivalent"])
            total += value
            by_type[e["type"]] = by_type.get(e["type"], Decimal(0)) + value
        return {"currency": base_currency, "balance": quantize(total, base_currency).__format__("f"),
                "by_type": {k: format(quantize(v, base_currency), "f") for k, v in by_type.items()},
                "unconverted_entries": unconverted}

    def export_csv(self, entries: list[dict]) -> str:
        buf = io.StringIO(newline="")
        writer = csv.writer(buf, lineterminator="\r\n")
        writer.writerow(CSV_HEADERS)
        for e in entries:
            b = e.get("breakdown") or {}
            writer.writerow([e["ts"], e["type"], e["amount"], e["currency"],
                             e.get("equivalent") or "no disponible", e.get("base_currency", ""), e.get("rate") or "",
                             e.get("booking_id", ""), e.get("promo_code", ""), b.get("modality_pct", ""),
                             b.get("promo_pct", ""), b.get("discount_total", ""), e.get("note", "")])
        return "\ufeff" + buf.getvalue()
