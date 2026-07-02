#!/usr/bin/env python3
"""Interactive entry point for trading_bot.

Prompts the user for inputs one by one instead of requiring command-line arguments.
"""

from __future__ import annotations

import os
import sys

from dotenv import load_dotenv

from bot.client import BinanceAPIError, BinanceFuturesClient, BinanceNetworkError
from bot.logging_config import setup_logging
from bot.orders import check_order, place_order
from bot.validators import validate_order_params


def get_credentials() -> tuple[str, str]:
    """Load credentials from .env or prompt for them."""
    load_dotenv()
    api_key = os.environ.get("BINANCE_API_KEY", "")
    api_secret = os.environ.get("BINANCE_API_SECRET", "")

    print("\n--- Credentials ---")
    if api_key and api_secret:
        print("[OK] Loaded API keys from .env file.")
    else:
        print("[!] API keys not found in .env file.")
        api_key = input("Enter Binance API Key: ").strip()
        api_secret = input("Enter Binance API Secret: ").strip()
        if not api_key or not api_secret:
            print("\n[X] FAILURE - API keys are required.")
            sys.exit(1)
            
    return api_key, api_secret


def prompt_place_order(client: BinanceFuturesClient) -> None:
    print("\n--- Place Order ---")
    symbol = input("Enter Symbol (e.g. BTCUSDT): ").strip()
    
    print("\nSide:")
    print("1. BUY")
    print("2. SELL")
    side_choice = input("Select Side (1 or 2): ").strip()
    side = "BUY" if side_choice == "1" else "SELL"
    
    print("\nOrder Type:")
    print("1. MARKET")
    print("2. LIMIT")
    print("3. STOP_LIMIT")
    type_choice = input("Select Type (1, 2, or 3): ").strip()
    
    order_type_map = {"1": "MARKET", "2": "LIMIT", "3": "STOP_LIMIT"}
    order_type = order_type_map.get(type_choice, "MARKET")
    
    quantity = input("\nEnter Quantity: ").strip()
    
    price = None
    if order_type in ("LIMIT", "STOP_LIMIT"):
        price = input("Enter Limit Price: ").strip()
        
    stop_price = None
    if order_type == "STOP_LIMIT":
        stop_price = input("Enter Stop Price: ").strip()

    try:
        validated = validate_order_params(
            symbol=symbol,
            side=side,
            order_type=order_type,
            quantity=quantity,
            price=price,
            stop_price=stop_price,
        )
    except ValueError as exc:
        print(f"\n[X] FAILURE - {exc}")
        return

    print("\nPlacing order...")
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
    except Exception as exc:
        _handle_api_error(exc)


def prompt_check_order(client: BinanceFuturesClient) -> None:
    print("\n--- Check Order ---")
    symbol = input("Enter Symbol (e.g. BTCUSDT): ").strip()
    
    order_id_str = input("Enter Order ID: ").strip()
    if not order_id_str.isdigit():
        print("\n[X] FAILURE - Order ID must be a number.")
        return
        
    order_id = int(order_id_str)
    
    print("\nChecking order...")
    try:
        check_order(client, symbol=symbol, order_id=order_id)
    except Exception as exc:
        _handle_api_error(exc)


def _handle_api_error(exc: Exception) -> None:
    if isinstance(exc, BinanceAPIError):
        print(f"\n[X] FAILURE - Binance API error {exc.code} (HTTP {exc.status_code}): {exc.message}")
    elif isinstance(exc, BinanceNetworkError):
        print(f"\n[X] FAILURE - {exc.detail}")
    else:
        print(f"\n[X] FAILURE - Unexpected error: {exc}")


def main() -> None:
    print("=======================================")
    print("      Trading Bot Interactive Mode     ")
    print("=======================================")
    
    setup_logging()
    api_key, api_secret = get_credentials()
    client = BinanceFuturesClient(api_key, api_secret)
    
    while True:
        print("\nWhat would you like to do?")
        print("1. Place an order")
        print("2. Check an order status")
        print("3. Exit")
        
        choice = input("Enter choice (1, 2, or 3): ").strip()
        
        if choice == "1":
            prompt_place_order(client)
        elif choice == "2":
            prompt_check_order(client)
        elif choice == "3":
            print("\nExiting. Goodbye!")
            break
        else:
            print("\nInvalid choice. Please enter 1, 2, or 3.")

if __name__ == "__main__":
    main()
