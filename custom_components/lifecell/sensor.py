"""Sensor platform for Lifecell integration."""

from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_MSISDN, DOMAIN
from .coordinator import LifecellDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Lifecell sensors from a config entry."""
    coordinator: LifecellDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    msisdn: str = entry.data[CONF_MSISDN]

    entities: list[LifecellSensor] = []

    # Balance sensors
    balances: list[dict[str, Any]] = coordinator.data.get("balances", [])
    for balance in balances:
        entities.append(LifecellBalanceSensor(coordinator, msisdn, balance))

    # Summary sensors
    summary: dict[str, str] = coordinator.data.get("summary", {})
    if "next_fee_date" in summary:
        entities.append(
            LifecellSummarySensor(
                coordinator,
                msisdn,
                key="next_fee_date",
                name="Next Fee Date",
                icon="mdi:calendar-clock",
                device_class=SensorDeviceClass.DATE,
                unit=None,
                state_class=None,
            )
        )
    if "suspend_date" in summary:
        entities.append(
            LifecellSummarySensor(
                coordinator,
                msisdn,
                key="suspend_date",
                name="Line Suspend Date",
                icon="mdi:calendar-remove",
                device_class=SensorDeviceClass.TIMESTAMP,
                unit=None,
                state_class=None,
            )
        )
    if "tariff_name" in summary:
        entities.append(
            LifecellSummarySensor(
                coordinator,
                msisdn,
                key="tariff_name",
                name="Tariff",
                icon="mdi:sim",
                device_class=None,
                unit=None,
                state_class=None,
            )
        )

    async_add_entities(entities)


def _device_info(msisdn: str) -> DeviceInfo:
    """Return shared device info for all sensors."""
    return DeviceInfo(
        identifiers={(DOMAIN, msisdn)},
        name=f"Lifecell {msisdn}",
        manufacturer="Lifecell",
        model="Mobile Account",
        entry_type=DeviceEntryType.SERVICE,
    )


class LifecellSensor(CoordinatorEntity, SensorEntity):
    """Base class for Lifecell sensors."""

    def __init__(
        self,
        coordinator: LifecellDataUpdateCoordinator,
        msisdn: str,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._msisdn = msisdn

    @property
    def device_info(self) -> DeviceInfo:
        """Return device info."""
        return _device_info(self._msisdn)


class LifecellBalanceSensor(LifecellSensor):
    """Sensor for a single balance entry from getBalances."""

    def __init__(
        self,
        coordinator: LifecellDataUpdateCoordinator,
        msisdn: str,
        balance: dict[str, Any],
    ) -> None:
        """Initialize the balance sensor."""
        super().__init__(coordinator, msisdn)
        self._code = balance["code"]
        self._balance_name = balance["name"]
        self._measure = balance["measure"]

        # Unique ID based on msisdn + balance code
        self._attr_unique_id = f"{msisdn}_{self._code}"

        # Configure sensor attributes based on measure type
        if self._measure == "UAH":
            self._attr_device_class = SensorDeviceClass.MONETARY
            self._attr_native_unit_of_measurement = "UAH"
            self._attr_state_class = SensorStateClass.MEASUREMENT
            self._attr_icon = "mdi:currency-uah"
        elif self._measure == "Bytes":
            self._attr_device_class = None
            self._attr_native_unit_of_measurement = "MB"
            self._attr_state_class = SensorStateClass.MEASUREMENT
            self._attr_icon = "mdi:wifi"
        elif self._measure == "Seconds":
            self._attr_device_class = None
            self._attr_native_unit_of_measurement = "min"
            self._attr_state_class = SensorStateClass.MEASUREMENT
            self._attr_icon = "mdi:phone"
        elif self._measure == "SMS":
            self._attr_device_class = None
            self._attr_native_unit_of_measurement = "SMS"
            self._attr_state_class = SensorStateClass.MEASUREMENT
            self._attr_icon = "mdi:message"
        else:
            self._attr_device_class = None
            self._attr_native_unit_of_measurement = self._measure or None
            self._attr_state_class = SensorStateClass.MEASUREMENT
            self._attr_icon = None

    @property
    def name(self) -> str:
        """Return the sensor name."""
        return self._balance_name

    @property
    def native_value(self) -> float | None:
        """Return the sensor value, converted to the appropriate unit."""
        balances: list[dict[str, Any]] = self.coordinator.data.get("balances", [])
        for balance in balances:
            if balance["code"] == self._code:
                amount: float = balance["amount"]
                if self._measure == "Bytes":
                    return round(amount / (1024 * 1024), 2)
                if self._measure == "Seconds":
                    return round(amount / 60, 1)
                return amount
        return None


class LifecellSummarySensor(LifecellSensor):
    """Sensor for summary data fields from getSummaryData."""

    def __init__(
        self,
        coordinator: LifecellDataUpdateCoordinator,
        msisdn: str,
        key: str,
        name: str,
        icon: str | None,
        device_class: SensorDeviceClass | None,
        unit: str | None,
        state_class: SensorStateClass | None,
    ) -> None:
        """Initialize the summary sensor."""
        super().__init__(coordinator, msisdn)
        self._key = key
        self._attr_name = name
        self._attr_unique_id = f"{msisdn}_{key}"
        self._attr_icon = icon
        self._attr_device_class = device_class
        self._attr_native_unit_of_measurement = unit
        self._attr_state_class = state_class

    @property
    def native_value(self) -> date | datetime | str | None:
        """Return the value from the summary data, parsed to the correct type."""
        summary: dict[str, str] = self.coordinator.data.get("summary", {})
        value = summary.get(self._key)
        if not value:
            return None

        if self._attr_device_class == SensorDeviceClass.DATE:
            # Value is ISO date string YYYY-MM-DD
            try:
                return date.fromisoformat(value)
            except ValueError:
                return None

        if self._attr_device_class == SensorDeviceClass.TIMESTAMP:
            # Value is ISO datetime string, potentially with offset
            try:
                dt = datetime.fromisoformat(value)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt
            except ValueError:
                return None

        return value
