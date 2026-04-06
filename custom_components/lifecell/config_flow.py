"""Config flow for Lifecell integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import LifecellApiClient, LifecellApiError, LifecellAuthError
from .const import (
    APPLICATION_KEY,
    BASE_URI,
    CONF_MSISDN,
    CONF_PASSWORD,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_MSISDN): str,
        vol.Required(CONF_PASSWORD): str,
    }
)


async def _validate_input(hass: HomeAssistant, data: dict[str, Any]) -> str:
    """Validate user input by attempting authentication.

    Returns the token on success.
    Raises LifecellAuthError or LifecellApiError on failure.
    """
    session = async_get_clientsession(hass)
    client = LifecellApiClient(
        session=session,
        base_uri=BASE_URI,
        msisdn=data[CONF_MSISDN],
        password=data[CONF_PASSWORD],
        app_key=APPLICATION_KEY,
    )
    return await client.async_sign_in()


class LifecellConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Lifecell."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            # Prevent duplicate entries for the same MSISDN
            await self.async_set_unique_id(user_input[CONF_MSISDN])
            self._abort_if_unique_id_configured()

            try:
                await _validate_input(self.hass, user_input)
            except LifecellAuthError:
                errors["base"] = "invalid_auth"
            except LifecellApiError:
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error during Lifecell config validation")
                errors["base"] = "unknown"
            else:
                return self.async_create_entry(
                    title=user_input[CONF_MSISDN],
                    data=user_input,
                )

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_DATA_SCHEMA,
            errors=errors,
        )
