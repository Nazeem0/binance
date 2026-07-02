"""Input validators for order parameters.

Every public function raises ``ValueError`` with a precise, user-friendly
message when validation fails.  Validation is intentionally strict so bad
data never reaches the network layer.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Optional

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

VALID_SIDES: set[str] = {"BUY", "SELL"}
VALID_ORDER_TYPES: set[str] = {"MARKET", "LIMIT", "STOP_LIMIT"}

# The Binance API spells it "STOP_MARKET" for stop-limit on Futures,
# but our CLI uses the friendlier "STOP_LIMIT" and we map it in orders.py.

# ---------------------------------------------------------------------------
# Individual field validators
# ---------------------------------------------------------------------------


def validate_symbol(symbol: str) -> str:
    """Return the uppercased symbol or raise on empty/invalid input."""
    if not symbol or not symbol.strip():
        raise ValueError("--symbol is required (e.g. BTCUSDT).")
    cleaned = symbol.strip().upper()
    if not cleaned.isalnum():
        raise ValueError(
            f"Symbol must be alphanumeric, got '{symbol}'."
        )
    return cleaned


def validate_side(side: str) -> str:
    """Return the uppercased side or raise if not BUY/SELL."""
    if not side:
        raise ValueError("--side is required (BUY or SELL).")
    upper = side.strip().upper()
    if upper not in VALID_SIDES:
        raise ValueError(
            f"--side must be one of {sorted(VALID_SIDES)}, got '{side}'."
        )
    return upper


def validate_order_type(order_type: str) -> str:
    """Return the normalised order type or raise."""
    if not order_type:
        raise ValueError("--type is required (MARKET, LIMIT, or STOP_LIMIT).")
    upper = order_type.strip().upper()
    if upper not in VALID_ORDER_TYPES:
        raise ValueError(
            f"--type must be one of {sorted(VALID_ORDER_TYPES)}, got '{order_type}'."
        )
    return upper


def _parse_positive_decimal(value: Optional[str], label: str) -> Decimal:
    """Parse *value* as a positive ``Decimal`` or raise."""
    if value is None:
        raise ValueError(f"--{label} is required but was not provided.")
    try:
        dec = Decimal(value)
    except InvalidOperation:
        raise ValueError(f"--{label} must be a valid number, got '{value}'.")
    if dec <= 0:
        raise ValueError(f"--{label} must be positive, got '{value}'.")
    return dec


def validate_quantity(quantity: Optional[str]) -> Decimal:
    """Return a positive ``Decimal`` quantity."""
    return _parse_positive_decimal(quantity, "quantity")


def validate_price(price: Optional[str], order_type: str) -> Optional[Decimal]:
    """Validate price: required for LIMIT / STOP_LIMIT, ignored for MARKET."""
    if order_type == "MARKET":
        return None
    return _parse_positive_decimal(price, "price")


def validate_stop_price(
    stop_price: Optional[str], order_type: str
) -> Optional[Decimal]:
    """Validate stop-price: required only for STOP_LIMIT."""
    if order_type != "STOP_LIMIT":
        return None
    return _parse_positive_decimal(stop_price, "stop-price")


# ---------------------------------------------------------------------------
# Aggregate validator
# ---------------------------------------------------------------------------


def validate_order_params(
    *,
    symbol: str,
    side: str,
    order_type: str,
    quantity: Optional[str],
    price: Optional[str],
    stop_price: Optional[str],
) -> dict:
    """Validate *all* order fields and return a cleaned dict.

    Raises ``ValueError`` with a descriptive message on the first
    failing check.

    Returns
    -------
    dict
        ``symbol``, ``side``, ``order_type``, ``quantity`` (Decimal),
        and optionally ``price`` / ``stop_price`` (Decimal | None).
    """
    validated_type = validate_order_type(order_type)
    return {
        "symbol": validate_symbol(symbol),
        "side": validate_side(side),
        "order_type": validated_type,
        "quantity": validate_quantity(quantity),
        "price": validate_price(price, validated_type),
        "stop_price": validate_stop_price(stop_price, validated_type),
    }
