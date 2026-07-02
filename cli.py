#!/usr/bin/env python3
"""CLI entry point for trading_bot.

Parses command-line arguments (or environment variables for credentials),
validates inputs, and delegates to the order-placement logic.  No HTTP
calls are made from this module — all network interaction lives in
``bot.client``.
"""

from __future__ import annotations

import argparse
import os
import sys

from dotenv import load_dotenv

from bot.client import BinanceAPIError, BinanceFuturesClient, BinanceNetworkError
from bot.logging_config import setup_logging
from bot.orders import check_order, place_order
from bot.validators import validate_order_params


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trading_bot",
        description="Place orders on Binance Futures Testnet (USDT-M).",
    )

    parser.add_argument(
        "--symbol",
        required=True,
        help="Trading pair symbol (e.g. BTCUSDT).",
    )
    parser.add_argument(
        "--check-order",
        action="store_true",
        help="Check the status of an existing order.",
    )
    parser.add_argument(
        "--order-id",
        type=int,
        help="Order ID to check (required with --check-order).",
    )
    parser.add_argument(
        "--side",
        choices=["BUY", "SELL"],
        help="Order side: BUY or SELL (required for placing orders).",
    )
    parser.add_argument(
        "--type",
        dest="order_type",
        choices=["MARKET", "LIMIT", "STOP_LIMIT"],
        help="Order type: MARKET, LIMIT, or STOP_LIMIT (required for placing orders).",
    )
    parser.add_argument(
        "--quantity",
        help="Order quantity (required for placing orders).",
    )
    parser.add_argument(
        "--price",
        default=None,
        help="Limit price (required for LIMIT and STOP_LIMIT).",
    )
    parser.add_argument(
        "--stop-price",
        default=None,
        help="Stop/trigger price (required for STOP_LIMIT).",
    )
    parser.add_argument(
        "--api-key",
        default=None,
        help="Binance API key (or set BINANCE_API_KEY env var).",
    )
    parser.add_argument(
        "--api-secret",
        default=None,
        help="Binance API secret (or set BINANCE_API_SECRET env var).",
    )

    return parser


def _resolve_credentials(args: argparse.Namespace) -> tuple[str, str]:
    """Return ``(api_key, api_secret)`` from CLI args or env vars."""
    api_key = args.api_key or os.environ.get("BINANCE_API_KEY", "")
    api_secret = args.api_secret or os.environ.get("BINANCE_API_SECRET", "")

    if not api_key:
        print(
            "[X] FAILURE - API key not provided. "
            "Use --api-key or set BINANCE_API_KEY.",
            file=sys.stderr,
        )
        sys.exit(1)
    if not api_secret:
        print(
            "[X] FAILURE - API secret not provided. "
            "Use --api-secret or set BINANCE_API_SECRET.",
            file=sys.stderr,
        )
        sys.exit(1)

    return api_key, api_secret


def main(argv: list[str] | None = None) -> None:
    """Parse arguments, validate, and place the order."""
    load_dotenv()
    logger = setup_logging()

    parser = _build_parser()
    args = parser.parse_args(argv)

    # --- Credentials -------------------------------------------------------
    api_key, api_secret = _resolve_credentials(args)

    # --- Execution ---------------------------------------------------------
    client = BinanceFuturesClient(api_key, api_secret)

    if args.check_order:
        if not args.order_id:
            print("\n[X] FAILURE - --order-id is required when using --check-order", file=sys.stderr)
            sys.exit(1)
            
        try:
            check_order(client, symbol=args.symbol, order_id=args.order_id)
        except BinanceAPIError as exc:
            logger.error("Binance API error: %s", exc)
            print(
                f"\n[X] FAILURE - Binance API error {exc.code} "
                f"(HTTP {exc.status_code}): {exc.message}",
                file=sys.stderr,
            )
            sys.exit(1)
        except BinanceNetworkError as exc:
            logger.error("Network error: %s", exc)
            print(
                f"\n[X] FAILURE - {exc.detail}",
                file=sys.stderr,
            )
            sys.exit(1)
        except Exception as exc:
            logger.exception("Unexpected error")
            print(
                f"\n[X] FAILURE - Unexpected error: {exc}",
                file=sys.stderr,
            )
            sys.exit(1)
            
    else:
        # Check that required order placement fields are present
        missing = [
            f"--{name}" for name, val in [
                ("side", args.side), 
                ("type", args.order_type), 
                ("quantity", args.quantity)
            ] if val is None
        ]
        
        if missing:
            print(f"\n[X] FAILURE - Placing an order requires: {', '.join(missing)}", file=sys.stderr)
            sys.exit(1)
            
        try:
            validated = validate_order_params(
                symbol=args.symbol,
                side=args.side,
                order_type=args.order_type,
                quantity=args.quantity,
                price=args.price,
                stop_price=args.stop_price,
            )
        except ValueError as exc:
            logger.error("Validation error: %s", exc)
            print(f"\n[X] FAILURE - {exc}", file=sys.stderr)
            sys.exit(1)

        try:
            place_order(
                client,
                symbol=validated["symbol"],
                side=validated["side"],
                order_type=validated["order_type"],
                quantity=validated["quantity"],
                price=validated["price"],
                stop_price=validated["stop_price"],
            )
        except BinanceAPIError as exc:
            logger.error("Binance API error: %s", exc)
            print(
                f"\n[X] FAILURE - Binance API error {exc.code} "
                f"(HTTP {exc.status_code}): {exc.message}",
                file=sys.stderr,
            )
            sys.exit(1)
        except BinanceNetworkError as exc:
            logger.error("Network error: %s", exc)
            print(
                f"\n[X] FAILURE - {exc.detail}",
                file=sys.stderr,
            )
            sys.exit(1)
        except Exception as exc:
            logger.exception("Unexpected error")
            print(
                f"\n[X] FAILURE - Unexpected error: {exc}",
                file=sys.stderr,
            )
            sys.exit(1)


if __name__ == "__main__":
    main()
