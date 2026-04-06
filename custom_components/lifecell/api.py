"""Lifecell API client."""

import base64
import hashlib
import hmac
import logging
import xml.etree.ElementTree as ET
from typing import Any

import aiohttp

_LOGGER = logging.getLogger(__name__)


class LifecellApiError(Exception):
    """Exception for Lifecell API errors."""


class LifecellAuthError(LifecellApiError):
    """Exception for authentication errors."""


class LifecellApiClient:
    """Client for the Lifecell mobile operator API."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        base_uri: str,
        msisdn: str,
        password: str,
        app_key: str,
    ) -> None:
        """Initialize the API client."""
        self._session = session
        self._base_uri = base_uri.rstrip("/")
        self._msisdn = msisdn
        self._password = password
        self._app_key = app_key

    def _compute_signature(self, path: str, params: dict[str, str]) -> str:
        """Compute HMAC-SHA1 signature for the request.

        Steps:
        1. Sort params alphabetically by key (excluding 'signature').
        2. Build string: {path}?{sorted_key=value pairs joined by &}&signature=
        3. HMAC-SHA1 sign with app_key.
        4. Base64 encode the result.
        """
        sorted_params = sorted(
            (k, v) for k, v in params.items() if k != "signature"
        )
        query_string = "&".join(f"{k}={v}" for k, v in sorted_params)
        message = f"{path}?{query_string}&signature="

        _LOGGER.debug("Signature message: %s", message)

        key_bytes = self._app_key.encode("utf-8")
        message_bytes = message.encode("utf-8")
        raw_hmac = hmac.new(key_bytes, message_bytes, hashlib.sha1).digest()
        signature = base64.b64encode(raw_hmac).decode("utf-8")

        _LOGGER.debug("Computed signature: %s", signature)
        return signature

    async def _make_request(self, path: str, params: dict[str, str]) -> str:
        """Build URL with signature and make a GET request, returning XML string."""
        signature = self._compute_signature(path, params)
        # Add signature raw to the dict; aiohttp will URL-encode it when building the URL
        params_with_sig = dict(params)
        params_with_sig["signature"] = signature

        url = f"{self._base_uri}{path}"
        _LOGGER.debug("Making request to %s with params %s", url, params_with_sig)

        try:
            async with self._session.get(url, params=params_with_sig) as response:
                response.raise_for_status()
                text = await response.text(encoding="utf-8")
                _LOGGER.debug("Response: %s", text)
                return text
        except aiohttp.ClientResponseError as err:
            raise LifecellApiError(
                f"HTTP error {err.status} for {url}: {err.message}"
            ) from err
        except aiohttp.ClientError as err:
            raise LifecellApiError(f"Network error for {url}: {err}") from err

    async def async_sign_in(self) -> str:
        """Authenticate and return a session token.

        Raises LifecellAuthError if authentication fails.
        """
        path = "/signIn"
        params = {
            "accessKeyCode": "7",
            "msisdn": self._msisdn,
            "superPassword": self._password,
        }

        xml_text = await self._make_request(path, params)

        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError as err:
            raise LifecellApiError(f"Failed to parse signIn response XML: {err}") from err

        response_code_el = root.find("responseCode")
        if response_code_el is None or response_code_el.text != "0":
            code = response_code_el.text if response_code_el is not None else "unknown"
            raise LifecellAuthError(
                f"Authentication failed with responseCode={code}"
            )

        token_el = root.find("token")
        if token_el is None or not token_el.text:
            raise LifecellAuthError("Authentication succeeded but no token in response")

        return token_el.text

    async def async_get_balances(self, token: str) -> list[dict[str, Any]]:
        """Fetch account balances.

        Returns a list of dicts:
            {
                "code": str,
                "amount": float,
                "measure": str,
                "name": str,
            }
        """
        path = "/getBalances"
        params = {
            "accessKeyCode": "7",
            "msisdn": self._msisdn,
            "token": token,
        }

        xml_text = await self._make_request(path, params)

        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError as err:
            raise LifecellApiError(
                f"Failed to parse getBalances response XML: {err}"
            ) from err

        response_code_el = root.find("responseCode")
        if response_code_el is None or response_code_el.text != "0":
            code = response_code_el.text if response_code_el is not None else "unknown"
            raise LifecellAuthError(
                f"getBalances failed with responseCode={code}"
            )

        balances: list[dict[str, Any]] = []
        for balance_el in root.findall("balance"):
            code = balance_el.get("code", "")
            amount_str = balance_el.get("amount", "0")
            try:
                amount = float(amount_str)
            except ValueError:
                amount = 0.0

            measure_el = balance_el.find("measure")
            measure = measure_el.text if measure_el is not None and measure_el.text else ""

            name_el = balance_el.find("name")
            name = name_el.text if name_el is not None and name_el.text else code

            balances.append(
                {
                    "code": code,
                    "amount": amount,
                    "measure": measure,
                    "name": name,
                }
            )

        return balances

    async def async_get_summary(self, token: str) -> dict[str, str]:
        """Fetch summary data.

        Returns a dict:
            {
                "next_fee_date": str (ISO date or empty),
                "suspend_date": str (ISO datetime or empty),
                "tariff_name": str,
            }
        """
        path = "/getSummaryData"
        params = {
            "accessKeyCode": "7",
            "msisdn": self._msisdn,
            "token": token,
        }

        xml_text = await self._make_request(path, params)

        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError as err:
            raise LifecellApiError(
                f"Failed to parse getSummaryData response XML: {err}"
            ) from err

        response_code_el = root.find("responseCode")
        if response_code_el is None or response_code_el.text != "0":
            code = response_code_el.text if response_code_el is not None else "unknown"
            raise LifecellAuthError(
                f"getSummaryData failed with responseCode={code}"
            )

        next_fee_date = ""
        suspend_date = ""

        for attr_el in root.iter("attribute"):
            attr_name = attr_el.get("name", "")
            attr_value = (attr_el.text or "").strip()

            if attr_name == "NEXT_FEE_CHARGING_DATE":
                # Format: DD.MM.YY → convert to ISO YYYY-MM-DD
                next_fee_date = _parse_next_fee_date(attr_value)
            elif attr_name == "LINE_SUSPEND_DATE":
                # Already ISO-like, keep as-is
                suspend_date = attr_value

        tariff_name = ""
        tariff_el = root.find(".//tariff/name")
        if tariff_el is not None and tariff_el.text:
            tariff_name = tariff_el.text.strip()

        return {
            "next_fee_date": next_fee_date,
            "suspend_date": suspend_date,
            "tariff_name": tariff_name,
        }


def _parse_next_fee_date(raw: str) -> str:
    """Parse DD.MM.YY date string and return ISO YYYY-MM-DD string."""
    if not raw:
        return ""
    parts = raw.split(".")
    if len(parts) != 3:
        return raw
    day, month, year_short = parts
    try:
        day_int = int(day)
        month_int = int(month)
        year_short_int = int(year_short)
    except ValueError:
        return raw

    # Assume 2000s for two-digit year
    year = 2000 + year_short_int
    return f"{year:04d}-{month_int:02d}-{day_int:02d}"
