"""Tasas de cambio: consulta diaria a un servicio publico, cache y conversiones con instantanea."""
from __future__ import annotations

import json
import time
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal

from .money import Money, dec, quantize

FX_URL = "https://open.er-api.com/v6/latest/USD"
BASE = "USD"
TTL_DAYS = 400


def fetch_public_rates(url: str = FX_URL) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "EasyReserves/1.0"})
    with urllib.request.urlopen(req, timeout=8) as resp:  # noqa: S310 (URL fija y publica)
        data = json.loads(resp.read().decode())
    if data.get("result") != "success":
        raise RuntimeError("Respuesta de tasas invalida")
    return {k: str(v) for k, v in data["rates"].items()}


def rate_from(snapshot: dict | None, frm: str, to: str) -> Decimal | None:
    """Tasa frm->to a partir de una instantanea; None si no hay datos (nunca se asume 1)."""
    if frm == to:
        return Decimal(1)
    rates = (snapshot or {}).get("rates") or {}
    base = (snapshot or {}).get("base", BASE)
    r_from = Decimal(1) if frm == base else (dec(rates[frm]) if frm in rates else None)
    r_to = Decimal(1) if to == base else (dec(rates[to]) if to in rates else None)
    if not r_from or not r_to:
        return None
    return r_to / r_from


def convert(amount: Money, to: str, snapshot: dict | None) -> tuple[Money | None, Decimal | None]:
    rate = rate_from(snapshot, amount.currency, to)
    if rate is None:
        return None, None
    return Money(quantize(amount.amount * rate, to), to), rate


class FxService:
    CACHE_SECONDS = 300

    def __init__(self, container, fetcher=None):
        self.c = container
        self.fetcher = fetcher or fetch_public_rates
        self._cache: tuple[float, dict | None] | None = None

    def latest(self) -> dict | None:
        if self._cache and time.time() - self._cache[0] < self.CACHE_SECONDS:
            return self._cache[1]
        items = self.c.repo("fx_rates").query(BASE, forward=False, limit=1)
        latest = items[0] if items else None
        self._cache = (time.time(), latest)
        return latest

    def snapshot(self, currencies) -> dict | None:
        latest = self.latest()
        if not latest:
            return None
        wanted = {c for c in currencies if c}
        rates = {k: v for k, v in latest["rates"].items() if k in wanted}
        return {"base": latest["base"], "date": latest["date"], "rates": rates}

    def convert(self, amount: Money, to: str, snapshot: dict | None):
        return convert(amount, to, snapshot)

    def refresh(self) -> dict | None:
        """Guarda la tasa del dia. Si falla se conserva la ultima y se emite una metrica."""
        try:
            rates = self.fetcher()
        except Exception:
            self.c.metrics.count("FxRefreshFailures")
            return None
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        item = {"base": BASE, "date": today, "rates": rates, "source": FX_URL,
                "fetched_at": datetime.now(timezone.utc).isoformat(),
                "ttl": int(time.time()) + TTL_DAYS * 86400}
        self.c.repo("fx_rates").put(item)
        self._cache = None
        return item
