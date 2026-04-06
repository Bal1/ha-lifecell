"""Button platform for Lifecell integration."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_MSISDN, DOMAIN
from .coordinator import LifecellDataUpdateCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Lifecell button from a config entry."""
    coordinator: LifecellDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    msisdn: str = entry.data[CONF_MSISDN]

    async_add_entities([LifecellRefreshButton(coordinator, msisdn)])


class LifecellRefreshButton(CoordinatorEntity, ButtonEntity):
    """Button to manually trigger a Lifecell data refresh."""

    def __init__(
        self,
        coordinator: LifecellDataUpdateCoordinator,
        msisdn: str,
    ) -> None:
        """Initialize the button."""
        super().__init__(coordinator)
        self._msisdn = msisdn
        self._attr_name = "Refresh"
        self._attr_unique_id = f"{msisdn}_refresh"
        self._attr_icon = "mdi:refresh"

    @property
    def device_info(self) -> DeviceInfo:
        """Return device info so the button appears on the same device."""
        return DeviceInfo(
            identifiers={(DOMAIN, self._msisdn)},
            name=f"Lifecell {self._msisdn}",
            manufacturer="Lifecell",
            model="Mobile Account",
        )

    async def async_press(self) -> None:
        """Handle button press by requesting coordinator refresh."""
        await self.coordinator.async_request_refresh()
