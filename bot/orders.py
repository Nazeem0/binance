"""Order placement logic.

Bridges the validated order parameters from the CLI layer to the
``BinanceFuturesClient``.  Responsible for:

* Mapping our CLI-friendly ``STOP_LIMIT`` type to the Binance API's
  ``STOP`` type (which is the stop-limit on Futures).
* Building the request payload and setting default ``timeInForce``.
* Printing a human-readable order summary and result to stdout.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any, Optional

from bot.client import BinanceFuturesClient

logger = logging.getLogger("trading_bot.orders")

# ---------------------------------------------------------------------------
# Binance API type mapping
# ---------------------------------------------------------------------------

# On Binance Futures the "STOP" order type behaves as a stop-limit when a
# price is provided, and "STOP_MARKET" when no price is given.  Our CLI
# exposes "STOP_LIMIT" for clarity and maps it here.
_ORDER_TYPE_MAP: dict[str, str] = {
    "MARKET": "MARKET",
    "LIMIT": "LIMIT",
    "STOP_LIMIT": "STOP",
}

DEFAULT_TIME_IN_FORCE = "GTC"


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------


def _fmt_decimal(value: Optional[Decimal]) -> str:
    """Format a Decimal for display, stripping trailing zeros."""
    if value is None:
        return "—"
    return f"{value:f}"


def print_order_summary(params: dict[str, Any]) -> None:
    """Print a human-readable summary of the order *before* sending."""
    lines = [
        "",
        "+--- Order Request --------------------------+",
        f"|  Symbol       : {params.get('symbol', '?'):<27}|",
        f"|  Side         : {params.get('side', '?'):<27}|",
        f"|  Type         : {params.get('type', '?'):<27}|",
        f"|  Quantity     : {params.get('quantity', '?'):<27}|",
    ]
    if "price" in params:
        lines.append(f"|  Price        : {params['price']:<27}|")
    if "stopPrice" in params:
        lines.append(f"|  Stop Price   : {params['stopPrice']:<27}|")
    if "timeInForce" in params:
        lines.append(f"|  Time-in-Force: {params['timeInForce']:<27}|")
    lines.append("+--------------------------------------------+")
    print("\n".join(lines))


def print_order_result(response: dict[str, Any]) -> None:
    """Print a concise, parsed view of the Binance order response."""
    order_id = response.get("orderId", response.get("algoId", "?"))
    status = response.get("status", response.get("algoStatus", "?"))
    executed_qty = response.get("executedQty", response.get("executedQuantity", "0"))
    avg_price = response.get("avgPrice", None)

    lines = [
        "",
        "+--- Order Response -------------------------+",
        f"|  Order ID     : {str(order_id):<27}|",
        f"|  Status       : {str(status):<27}|",
        f"|  Executed Qty : {str(executed_qty):<27}|",
    ]
    if avg_price is not None:
        lines.append(f"|  Avg Price    : {str(avg_price):<27}|")
    lines.append("+--------------------------------------------+")
    print("\n".join(lines))


# ---------------------------------------------------------------------------
# Core order function
# ---------------------------------------------------------------------------


def place_order(
    client: BinanceFuturesClient,
    *,
    symbol: str,
    side: str,
    order_type: str,
    quantity: Decimal,
    price: Optional[Decimal] = None,
    stop_price: Optional[Decimal] = None,
) -> dict[str, Any]:
    """Build the API payload, send the order, and print the result.

    Parameters
    ----------
    client
        An authenticated ``BinanceFuturesClient`` instance.
    symbol, side, order_type, quantity, price, stop_price
        Pre-validated order parameters (see ``validators.py``).

    Returns
    -------
    dict
        The raw JSON response from Binance.
    """
    api_type = _ORDER_TYPE_MAP[order_type]

    payload: dict[str, Any] = {
        "symbol": symbol,
        "side": side,
        "type": api_type,
        "quantity": _fmt_decimal(quantity),
    }

    # LIMIT and STOP require price + timeInForce.
    if order_type in ("LIMIT", "STOP_LIMIT"):
        payload["price"] = _fmt_decimal(price)
        payload["timeInForce"] = DEFAULT_TIME_IN_FORCE

    # STOP requires a stopPrice.
    if order_type == "STOP_LIMIT":
        payload["stopPrice"] = _fmt_decimal(stop_price)

    logger.info(
        "Placing %s %s order for %s %s",
        side,
        order_type,
        _fmt_decimal(quantity),
        symbol,
    )

    print_order_summary(payload)

    # Binance recently moved conditional orders to a dedicated algo endpoint.
    if api_type in ("STOP", "STOP_MARKET", "TAKE_PROFIT", "TAKE_PROFIT_MARKET"):
        payload["algoType"] = "CONDITIONAL"
        if "stopPrice" in payload:
            payload["triggerPrice"] = payload.pop("stopPrice")
        response = client.place_algo_order(payload)
    else:
        response = client.place_order(payload)

    logger.info(
        "Order %s placed — status=%s, executedQty=%s",
        response.get("orderId", response.get("algoId", "?")),
        response.get("status", response.get("algoStatus", "?")),
        response.get("executedQty", "0"),
    )

    print_order_result(response)

    status = response.get("status", response.get("algoStatus", ""))
    if status in ("NEW", "FILLED", "PARTIALLY_FILLED"):
        print("\n[OK] SUCCESS - order accepted by Binance.")
    else:
        print(f"\n[!]  Order returned with status: {status}")

    return response


def check_order(
    client: BinanceFuturesClient,
    *,
    symbol: str,
    order_id: int,
) -> dict[str, Any]:
    """Query an existing order and print its status."""
    logger.info("Checking order %s for %s", order_id, symbol)
    
    response = client.get_order(symbol, order_id)
    
    print_order_result(response)
    
    status = response.get("status", response.get("algoStatus", ""))
    if status in ("NEW", "PARTIALLY_FILLED"):
        print("\n[OK] Order is currently active.")
    elif status == "FILLED":
        print("\n[OK] Order has been fully filled.")
    elif status == "CANCELED":
        print("\n[!] Order was canceled.")
    else:
        print(f"\n[!] Order status is: {status}")
        
    return response
