from decimal import Decimal, ROUND_HALF_UP

from geoalchemy2.elements import WKTElement
from geoalchemy2.shape import to_shape

from app.core.errors import AppError

MONEY = Decimal("0.01")


def money(value) -> Decimal:
    if value is None:
        raise AppError("INVALID_AMOUNT", "Amount is required", 422)
    try:
        amount = Decimal(str(value))
    except Exception as exc:
        raise AppError("INVALID_AMOUNT", "Amount is not a valid number", 422) from exc
    if amount.is_nan() or amount.is_infinite():
        raise AppError("INVALID_AMOUNT", "Amount is not a valid number", 422)
    return amount.quantize(MONEY, rounding=ROUND_HALF_UP)


def money_str(value: Decimal | None) -> str | None:
    if value is None:
        return None
    return f"{Decimal(value).quantize(MONEY):f}"


def point(lat: float | None, lng: float | None):
    if lat is None and lng is None:
        return None
    if lat is None or lng is None:
        raise AppError("INVALID_COORDINATES", "Provide both latitude and longitude", 422)
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise AppError("INVALID_COORDINATES", "Coordinates are out of range", 422)
    return WKTElement(f"POINT({lng} {lat})", srid=4326)


def latlng(value) -> tuple[float | None, float | None]:
    if value is None:
        return None, None
    shape = to_shape(value)
    return float(shape.y), float(shape.x)


def totals_net(income: dict[str, Decimal], outcome: dict[str, Decimal]) -> dict[str, Decimal]:
    """Net per currency. Currencies are never added together."""
    currencies = set(income) | set(outcome)
    return {code: income.get(code, Decimal("0.00")) - outcome.get(code, Decimal("0.00")) for code in sorted(currencies)}
