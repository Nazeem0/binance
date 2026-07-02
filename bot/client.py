"""Signed REST client for Binance Futures Testnet (USDT-M).

Handles HMAC-SHA256 request signing, timestamping, and response parsing.
All outgoing requests and incoming responses are logged with sensitive
values redacted (see ``logging_config``).
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import time
from typing import Any, Optional
from urllib.parse import urlencode

import requests

logger = logging.getLogger("trading_bot.client")

# ---------------------------------------------------------------------------
# Defaults
# ---------------------------------------------------------------------------

BASE_URL = "https://testnet.binancefuture.com"
DEFAULT_RECV_WINDOW = 5000
DEFAULT_TIMEOUT = 10  # seconds


# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------


class BinanceAPIError(Exception):
    """Raised when Binance returns a non-2xx response with an error payload."""

    def __init__(self, status_code: int, code: int, message: str) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        super().__init__(
            f"Binance API error {code} (HTTP {status_code}): {message}"
        )


class BinanceNetworkError(Exception):
    """Raised on connection / timeout failures."""

    def __init__(self, detail: str) -> None:
        self.detail = detail
        super().__init__(f"Network error: {detail}")


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------


class BinanceFuturesClient:
    """Thin, signed REST wrapper for the Binance Futures Testnet API.

    Parameters
    ----------
    api_key : str
        Public API key (sent via ``X-MBX-APIKEY`` header).
    api_secret : str
        Secret key used for HMAC-SHA256 signing.  **Never logged.**
    base_url : str
        API base URL; defaults to the testnet endpoint.
    recv_window : int
        ``recvWindow`` parameter appended to every signed request.
    timeout : int
        HTTP request timeout in seconds.
    """

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        *,
        base_url: str = BASE_URL,
        recv_window: int = DEFAULT_RECV_WINDOW,
        timeout: int = DEFAULT_TIMEOUT,
    ) -> None:
        if not api_key:
            raise ValueError("API key must not be empty.")
        if not api_secret:
            raise ValueError("API secret must not be empty.")

        self._api_key = api_key
        self._api_secret = api_secret
        self._base_url = base_url.rstrip("/")
        self._recv_window = recv_window
        self._timeout = timeout

        self._session = requests.Session()
        self._session.headers.update({"X-MBX-APIKEY": self._api_key})

    # -- Signing ------------------------------------------------------------

    def _sign(self, params: dict[str, Any]) -> dict[str, Any]:
        """Add ``timestamp``, ``recvWindow``, and ``signature`` to *params*.

        Returns a **new** dict so the caller's original is not mutated.
        """
        signed = dict(params)
        signed["timestamp"] = int(time.time() * 1000)
        signed["recvWindow"] = self._recv_window

        query_string = urlencode(signed)
        signature = hmac.new(
            self._api_secret.encode("utf-8"),
            query_string.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        signed["signature"] = signature
        return signed

    # -- HTTP helpers -------------------------------------------------------

    def _request(
        self,
        method: str,
        path: str,
        params: Optional[dict[str, Any]] = None,
        signed: bool = False,
    ) -> dict[str, Any]:
        """Send an HTTP request and return the parsed JSON body.

        Raises
        ------
        BinanceAPIError
            On non-2xx responses carrying a Binance error payload.
        BinanceNetworkError
            On connection or timeout failures.
        """
        url = f"{self._base_url}{path}"
        params = dict(params or {})

        if signed:
            params = self._sign(params)

        # Log outgoing request (signature redacted by the logging filter).
        logger.debug(
            ">>> %s %s params=%s",
            method.upper(),
            url,
            urlencode(params) if params else "(none)",
        )

        try:
            response = self._session.request(
                method,
                url,
                params=params,
                timeout=self._timeout,
            )
        except requests.exceptions.Timeout as exc:
            raise BinanceNetworkError(
                f"Request to {path} timed out after {self._timeout}s."
            ) from exc
        except requests.exceptions.ConnectionError as exc:
            raise BinanceNetworkError(
                f"Could not connect to {self._base_url}: {exc}"
            ) from exc
        except requests.exceptions.RequestException as exc:
            raise BinanceNetworkError(str(exc)) from exc

        # Log raw response.
        logger.debug(
            "<<< %s %s  status=%d  body=%s",
            method.upper(),
            url,
            response.status_code,
            response.text[:2000],
        )

        # Handle non-2xx -------------------------------------------------------
        if not response.ok:
            try:
                body = response.json()
                code = body.get("code", response.status_code)
                msg = body.get("msg", response.text)
            except ValueError:
                code = response.status_code
                msg = response.text
            raise BinanceAPIError(response.status_code, code, msg)

        return response.json()

    # -- Public endpoints ---------------------------------------------------

    def ping(self) -> dict[str, Any]:
        """Check connectivity to the API (``GET /fapi/v1/ping``)."""
        return self._request("GET", "/fapi/v1/ping")

    def server_time(self) -> dict[str, Any]:
        """Fetch the server time (``GET /fapi/v1/time``)."""
        return self._request("GET", "/fapi/v1/time")

    # -- Signed endpoints ---------------------------------------------------

    def place_order(self, params: dict[str, Any]) -> dict[str, Any]:
        """Place a new standard order (``POST /fapi/v1/order``).

        Parameters
        ----------
        params : dict
            Order parameters as expected by the Binance API
            (``symbol``, ``side``, ``type``, ``quantity``, etc.).
            Signing fields are added automatically.
        """
        return self._request("POST", "/fapi/v1/order", params=params, signed=True)

    def place_algo_order(self, params: dict[str, Any]) -> dict[str, Any]:
        """Place a new algorithmic/conditional order (``POST /fapi/v1/algoOrder``).
        
        Use this for STOP, STOP_MARKET, TAKE_PROFIT, TAKE_PROFIT_MARKET, and
        TRAILING_STOP_MARKET orders.
        """
        return self._request("POST", "/fapi/v1/algoOrder", params=params, signed=True)

    def get_order(
        self, symbol: str, order_id: int
    ) -> dict[str, Any]:
        """Query an existing order (``GET /fapi/v1/order``)."""
        return self._request(
            "GET",
            "/fapi/v1/order",
            params={"symbol": symbol, "orderId": order_id},
            signed=True,
        )
