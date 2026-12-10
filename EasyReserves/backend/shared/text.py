import re
import unicodedata
from datetime import datetime, timezone

from .errors import ValidationError


def fold(value) -> str:
    """Minusculas y sin tildes, para buscadores."""
    s = unicodedata.normalize("NFD", str(value or ""))
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower()


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def parse_utc(value) -> datetime:
    """Fechas sin zona horaria se interpretan como UTC."""
    if isinstance(value, datetime):
        dt = value
    else:
        try:
            dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValidationError("Fecha no valida") from exc
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def iso_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def city_zone_key(country: str, city: str, zone: str) -> str | None:
    """Clave normalizada 'pais|ciudad|zona'. Sin zona no hay clave (la empresa no aparece como proveedor)."""
    if not (country and city and zone):
        return None
    return "|".join(re.sub(r"\s+", " ", fold(x).strip()) for x in (country, city, zone))
