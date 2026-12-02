"""Binary sensors for Raspberry Pi Power Supply Checker NG."""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass
import logging
from typing import TYPE_CHECKING

import rpi_bad_power

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.issue_registry import IssueSeverity, async_create_issue

from .const import (
    DESCRIPTION_NORMALIZED,
    DESCRIPTION_UNDER_VOLTAGE,
    DOMAIN,
    ISSUE_UNDER_VOLTAGE,
    WATCHER_RETRY_DELAY,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from rpi_bad_power import ThrottledStatus, UnderVoltage

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from . import RpiPowerNGConfigEntry, RpiPowerRuntimeData

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, kw_only=True)
class RpiThrottledBinarySensorDescription(BinarySensorEntityDescription):
    """Describes a Raspberry Pi firmware throttled diagnostic binary sensor."""

    value_fn: Callable[[ThrottledStatus], bool]
    occurred_fn: Callable[[ThrottledStatus], bool]


THROTTLED_SENSOR_DESCRIPTIONS: tuple[RpiThrottledBinarySensorDescription, ...] = (
    RpiThrottledBinarySensorDescription(
        key="arm_frequency_capped",
        translation_key="arm_frequency_capped",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda status: status.arm_frequency_capped,
        occurred_fn=lambda status: status.arm_frequency_capped_occurred,
    ),
    RpiThrottledBinarySensorDescription(
        key="throttled",
        translation_key="throttled",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda status: status.throttled,
        occurred_fn=lambda status: status.throttled_occurred,
    ),
    RpiThrottledBinarySensorDescription(
        key="soft_temp_limit",
        translation_key="soft_temp_limit",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda status: status.soft_temp_limit,
        occurred_fn=lambda status: status.soft_temp_limit_occurred,
    ),
)


def _device_info(entry_id: str) -> DeviceInfo:
    """Build shared DeviceInfo for the host Raspberry Pi."""
    return DeviceInfo(
        manufacturer="Raspberry Pi",
        identifiers={(DOMAIN, entry_id)},
        name="Raspberry Pi",
    )


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    config_entry: RpiPowerNGConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Raspberry Pi Power Supply Checker NG binary sensors."""
    runtime_data = config_entry.runtime_data
    entities: list[BinarySensorEntity] = [
        RaspberryPiPowerBinarySensor(config_entry, runtime_data)
    ]

    if runtime_data.throttled_supported and runtime_data.initial_throttled is not None:
        entities.extend(
            RaspberryPiThrottledBinarySensor(
                config_entry,
                description,
                runtime_data.initial_throttled,
            )
            for description in THROTTLED_SENSOR_DESCRIPTIONS
        )

    async_add_entities(entities)


class RaspberryPiPowerBinarySensor(BinarySensorEntity):
    """Binary sensor representing Raspberry Pi under-voltage status."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "power_status"
    _attr_has_entity_name = True

    def __init__(
        self,
        config_entry: RpiPowerNGConfigEntry,
        runtime_data: RpiPowerRuntimeData,
    ) -> None:
        """Initialize the power status binary sensor."""
        self._config_entry = config_entry
        self._under_voltage: UnderVoltage = runtime_data.client
        self._supports_push = runtime_data.supports_push
        self._watch_task: asyncio.Task[None] | None = None

        self._attr_should_poll = not runtime_data.supports_push
        self._attr_unique_id = f"{config_entry.entry_id}_power_status"
        self._attr_is_on = runtime_data.initial_under_voltage
        self._attr_available = True
        self._attr_extra_state_attributes = {
            "monitoring_mode": "push" if runtime_data.supports_push else "polling"
        }
        self._attr_device_info = _device_info(config_entry.entry_id)

    def _report_under_voltage(self) -> None:
        """Log a warning and raise a persistent fixable repair issue."""
        _LOGGER.warning(DESCRIPTION_UNDER_VOLTAGE)
        async_create_issue(
            self.hass,
            DOMAIN,
            ISSUE_UNDER_VOLTAGE,
            is_fixable=True,
            is_persistent=True,
            severity=IssueSeverity.CRITICAL,
            translation_key=ISSUE_UNDER_VOLTAGE,
        )

    def _handle_value(self, value: bool) -> None:
        """Process a newly read under-voltage state."""
        self._attr_available = True
        if self._attr_is_on != value:
            if value:
                self._report_under_voltage()
            elif self._attr_is_on:
                _LOGGER.debug(DESCRIPTION_NORMALIZED)
            self._attr_is_on = value

    async def async_added_to_hass(self) -> None:
        """Start real-time kernel sysfs_notify watcher when added to Home Assistant."""
        await super().async_added_to_hass()
        if self._attr_is_on:
            self._report_under_voltage()

        if self._supports_push:
            self._watch_task = self._config_entry.async_create_background_task(
                self.hass,
                self._async_watch_loop(),
                name=f"{DOMAIN}_watcher_{self._config_entry.entry_id}",
            )

    async def async_will_remove_from_hass(self) -> None:
        """Stop the background watcher task cleanly on unload/removal."""
        if self._watch_task is not None:
            self._watch_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._watch_task
            self._watch_task = None
        await super().async_will_remove_from_hass()

    async def _async_watch_loop(self) -> None:
        """Listen for kernel POLLPRI events and recover from transient sysfs errors."""
        while True:
            try:
                async with self._under_voltage.async_watch(
                    emit_initial=False
                ) as watcher:
                    async for value in watcher:
                        self._handle_value(value)
                        self.async_write_ha_state()
                break
            except asyncio.CancelledError:
                raise
            except OSError as err:
                if self._attr_available:
                    _LOGGER.warning("Lost Raspberry Pi power monitor stream: %s", err)
                self._attr_available = False
                self.async_write_ha_state()
                await asyncio.sleep(WATCHER_RETRY_DELAY)
                try:
                    value = await self.hass.async_add_executor_job(
                        self._under_voltage.get
                    )
                except OSError:
                    continue
                self._handle_value(value)
                self.async_write_ha_state()

    async def async_update(self) -> None:
        """Poll under-voltage status on systems without sysfs_notify push support."""
        try:
            value = await self.hass.async_add_executor_job(self._under_voltage.get)
        except OSError as err:
            if self._attr_available:
                _LOGGER.warning("Failed to read Raspberry Pi power status: %s", err)
            self._attr_available = False
            return
        self._handle_value(value)


class RaspberryPiThrottledBinarySensor(BinarySensorEntity):
    """Diagnostic binary sensor for Raspberry Pi ``get_throttled`` firmware flags."""

    entity_description: RpiThrottledBinarySensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        config_entry: RpiPowerNGConfigEntry,
        description: RpiThrottledBinarySensorDescription,
        initial_status: ThrottledStatus,
    ) -> None:
        """Initialize a throttled diagnostic binary sensor."""
        self.entity_description = description
        self._attr_unique_id = f"{config_entry.entry_id}_{description.key}"
        self._attr_device_info = _device_info(config_entry.entry_id)
        self._apply_status(initial_status)

    def _apply_status(self, status: ThrottledStatus) -> None:
        """Update state and sticky attributes from a decoded ThrottledStatus."""
        self._attr_available = True
        self._attr_is_on = self.entity_description.value_fn(status)
        self._attr_extra_state_attributes = {
            "occurred_since_boot": self.entity_description.occurred_fn(status),
            "raw_bitmask": hex(status.raw),
        }

    async def async_update(self) -> None:
        """Poll the legacy ``get_throttled`` sysfs interface."""
        reader = getattr(rpi_bad_power, "get_throttled_status", None)
        if not callable(reader):
            self._attr_available = False
            return

        try:
            status: ThrottledStatus | None = await self.hass.async_add_executor_job(
                reader
            )
        except OSError as err:
            if self._attr_available:
                _LOGGER.warning("Failed to read Raspberry Pi throttled status: %s", err)
            self._attr_available = False
            return

        if status is None:
            self._attr_available = False
            return

        self._apply_status(status)
