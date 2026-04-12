"""Data update coordinator for Lifecell integration."""

import logging
from datetime import datetime
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import LifecellApiClient, LifecellApiError, LifecellAuthError
from .const import (
    DAY_END_HOUR,
    DAY_START_HOUR,
    DOMAIN,
    UPDATE_INTERVAL_DAY,
    UPDATE_INTERVAL_NIGHT,
)

_LOGGER = logging.getLogger(__name__)


class LifecellDataUpdateCoordinator(DataUpdateCoordinator):
    """Coordinator to manage fetching Lifecell data."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: LifecellApiClient,
        msisdn: str,
    ) -> None:
        """Initialize the coordinator."""
        self._client = client
        self._msisdn = msisdn
        self.token: str | None = None
        self._midnight_unsub = None

        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{msisdn}",
            update_interval=self._get_update_interval(),
        )

        self._midnight_unsub = async_track_time_change(
            hass,
            self._async_midnight_refresh,
            hour=0,
            minute=5,
            second=5,
        )

    async def _async_midnight_refresh(self, _: datetime) -> None:
        """Force a refresh at 00:05 to get fresh daily data."""
        _LOGGER.debug("Midnight refresh triggered for %s", self._msisdn)
        await self.async_request_refresh()

    async def async_shutdown(self) -> None:
        """Cancel the midnight listener on shutdown."""
        if self._midnight_unsub is not None:
            self._midnight_unsub()
            self._midnight_unsub = None
        await super().async_shutdown()

    def _get_update_interval(self):
        """Return update interval based on current local hour."""
        current_hour = datetime.now().hour
        if DAY_START_HOUR <= current_hour < DAY_END_HOUR:
            return UPDATE_INTERVAL_DAY
        return UPDATE_INTERVAL_NIGHT

    async def _async_refresh(self, *args, **kwargs) -> None:
        """Update the update_interval before refreshing data."""
        self.update_interval = self._get_update_interval()
        await super()._async_refresh(*args, **kwargs)

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch data from Lifecell API, re-authenticating if needed."""
        try:
            return await self._fetch_data()
        except LifecellAuthError:
            _LOGGER.debug(
                "Auth error encountered, re-authenticating for %s", self._msisdn
            )
            self.token = None
            return await self._fetch_data()
        except LifecellApiError as err:
            raise UpdateFailed(f"Error communicating with Lifecell API: {err}") from err

    async def _fetch_data(self) -> dict[str, Any]:
        """Fetch data, obtaining a token first if not available."""
        if self.token is None:
            _LOGGER.debug("No token available, signing in for %s", self._msisdn)
            try:
                self.token = await self._client.async_sign_in()
                _LOGGER.info("Successfully authenticated for %s", self._msisdn)
            except LifecellAuthError as err:
                raise UpdateFailed(
                    f"Failed to authenticate with Lifecell API: {err}"
                ) from err

        try:
            balances = await self._client.async_get_balances(self.token)
            summary = await self._client.async_get_summary(self.token)
        except LifecellAuthError:
            # Token may have expired; propagate so caller can re-auth
            self.token = None
            raise

        return {
            "balances": balances,
            "summary": summary,
        }
