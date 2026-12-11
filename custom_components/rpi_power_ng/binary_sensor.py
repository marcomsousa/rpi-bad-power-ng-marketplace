"""Binary sensors for Raspberry Pi Power Supply Checker NG."""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.helpers.issue_registry import IssueSeverity, async_create_issue
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import (
    RpiHardwareCoordinator,
    RpiThrottledCoordinator,
    build_device_info,
)
from .const import (
    DESCRIPTION_NORMALIZED,
    DESCRIPTION_UNDER_VOLTAGE,
    DOMAIN,
    ISSUE_UNDER_VOLTAGE,
    WATCHER_RETRY_MAX_DELAY,
    WATCHER_RETRY_MIN_DELAY,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from rpi_bad_power_ng import ThrottledStatus, UnderVoltage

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

    if runtime_data.throttled_coordinator is not None:
        entities.extend(
            RaspberryPiThrottledBinarySensor(
                config_entry,
                runtime_data.throttled_coordinator,
                description,
            )
            for description in THROTTLED_SENSOR_DESCRIPTIONS
        )

    metrics = runtime_data.hardware_coordinator.data
    if metrics.nvme is not None and metrics.nvme.alarm is not None:
        entities.append(
            RaspberryPiNvmeAlarmBinarySensor(
                config_entry,
                runtime_data.hardware_coordinator,
            )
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
        self._attr_device_info = build_device_info(
            config_entry.entry_id, runtime_data.board_info
        )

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
        retry_delay = WATCHER_RETRY_MIN_DELAY
        while True:
            try:
                async with self._under_voltage.async_watch(
                    emit_initial=True
                ) as watcher:
                    async for value in watcher:
                        retry_delay = WATCHER_RETRY_MIN_DELAY
                        was_available = self._attr_available
                        prev_is_on = self._attr_is_on
                        self._handle_value(value)
                        if not was_available or prev_is_on != self._attr_is_on:
                            self.async_write_ha_state()
                _LOGGER.debug("Raspberry Pi power monitor stream ended cleanly")
                break
            except asyncio.CancelledError:
                raise
            except OSError as err:
                if self._attr_available:
                    _LOGGER.warning("Lost Raspberry Pi power monitor stream: %s", err)
                self._attr_available = False
                self.async_write_ha_state()
                await asyncio.sleep(retry_delay)
                retry_delay = min(retry_delay * 2, WATCHER_RETRY_MAX_DELAY)

    async def async_update(self) -> None:
        """Poll under-voltage status on systems without sysfs_notify push support."""
        if self._watch_task is not None and not self._watch_task.done():
            return
        try:
            value = await self.hass.async_add_executor_job(self._under_voltage.get)
        except OSError as err:
            if self._attr_available:
                _LOGGER.warning("Failed to read Raspberry Pi power status: %s", err)
            self._attr_available = False
            return
        self._handle_value(value)


class RaspberryPiThrottledBinarySensor(
    CoordinatorEntity[RpiThrottledCoordinator], BinarySensorEntity
):
    """Diagnostic binary sensor for Raspberry Pi ``get_throttled`` firmware flags."""

    entity_description: RpiThrottledBinarySensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        config_entry: RpiPowerNGConfigEntry,
        coordinator: RpiThrottledCoordinator,
        description: RpiThrottledBinarySensorDescription,
    ) -> None:
        """Initialize a throttled diagnostic binary sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{config_entry.entry_id}_{description.key}"
        self._attr_device_info = build_device_info(
            config_entry.entry_id, config_entry.runtime_data.board_info
        )

    @property
    def is_on(self) -> bool:
        """Return True if the firmware flag is currently active."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return sticky flag and raw bitmask attributes."""
        status = self.coordinator.data
        return {
            "occurred_since_boot": self.entity_description.occurred_fn(status),
            "raw_bitmask": hex(status.raw),
        }


class RaspberryPiNvmeAlarmBinarySensor(
    CoordinatorEntity[RpiHardwareCoordinator], BinarySensorEntity
):
    """Diagnostic binary sensor reporting the NVMe ``temp1_alarm`` sysfs flag."""

    _attr_device_class = BinarySensorDeviceClass.HEAT
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "nvme_thermal_alarm"
    _attr_has_entity_name = True

    def __init__(
        self,
        config_entry: RpiPowerNGConfigEntry,
        coordinator: RpiHardwareCoordinator,
    ) -> None:
        """Initialize the NVMe thermal alarm binary sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{config_entry.entry_id}_nvme_thermal_alarm"
        self._attr_device_info = build_device_info(
            config_entry.entry_id, config_entry.runtime_data.board_info
        )

    @property
    def available(self) -> bool:
        """Return True if coordinator succeeded and NVMe alarm sysfs is readable."""
        nvme = self.coordinator.data.nvme
        return super().available and nvme is not None and nvme.alarm is not None

    @property
    def is_on(self) -> bool | None:
        """Return True when the NVMe thermal alarm is asserted."""
        nvme = self.coordinator.data.nvme
        return nvme.alarm if nvme is not None else None
