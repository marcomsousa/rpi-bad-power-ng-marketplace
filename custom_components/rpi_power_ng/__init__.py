"""The Raspberry Pi Power Supply Checker NG integration."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
import logging
from typing import TYPE_CHECKING

from rpi_bad_power_ng import (
    BoardInfo,
    HardwareMetrics,
    ThrottledStatus,
    UnderVoltage,
    get_board_info,
    get_hardware_metrics,
    get_throttled_status,
    new_under_voltage,
)

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, ISSUE_UNDER_VOLTAGE

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.SENSOR]
HARDWARE_SCAN_INTERVAL = timedelta(seconds=30)


class RpiHardwareCoordinator(DataUpdateCoordinator[HardwareMetrics]):
    """Coordinator polling read-only Raspberry Pi sysfs hardware metrics."""

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: RpiPowerNGConfigEntry,
    ) -> None:
        """Initialize the hardware telemetry coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"{DOMAIN}_hardware",
            update_interval=HARDWARE_SCAN_INTERVAL,
            always_update=False,
        )

    async def _async_update_data(self) -> HardwareMetrics:
        """Read thermal, fan, CPU frequency, and NVMe sysfs metrics in executor."""
        return await self.hass.async_add_executor_job(get_hardware_metrics)


class RpiThrottledCoordinator(DataUpdateCoordinator[ThrottledStatus]):
    """Coordinator polling the legacy ``get_throttled`` firmware bitmask once."""

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: RpiPowerNGConfigEntry,
    ) -> None:
        """Initialize the throttled bitmask coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"{DOMAIN}_throttled",
            update_interval=HARDWARE_SCAN_INTERVAL,
            always_update=False,
        )

    async def _async_update_data(self) -> ThrottledStatus:
        """Read and decode ``get_throttled`` in an executor thread."""
        try:
            status = await self.hass.async_add_executor_job(get_throttled_status)
        except OSError as err:
            raise UpdateFailed(
                f"Failed to read Raspberry Pi throttled status: {err}"
            ) from err
        if status is None:
            raise UpdateFailed("Raspberry Pi get_throttled sysfs file is unavailable")
        return status


@dataclass(slots=True)
class RpiPowerRuntimeData:
    """Runtime data stored on the config entry."""

    client: UnderVoltage
    initial_under_voltage: bool
    supports_push: bool
    throttled_coordinator: RpiThrottledCoordinator | None
    board_info: BoardInfo
    hardware_coordinator: RpiHardwareCoordinator


type RpiPowerNGConfigEntry = ConfigEntry[RpiPowerRuntimeData]


def safe_get_throttled_status() -> ThrottledStatus | None:
    """Read decoded ``get_throttled`` bitmask if exposed by kernel."""
    try:
        return get_throttled_status()
    except OSError as err:
        _LOGGER.debug("Failed to read get_throttled status: %s", err)
        return None


def build_device_info(entry_id: str, board_info: BoardInfo) -> DeviceInfo:
    """Build enriched Home Assistant DeviceInfo from board identity metadata."""
    hw_version: str | None = None
    if board_info.pcb_revision and board_info.revision:
        hw_version = f"Rev {board_info.pcb_revision} ({board_info.revision})"
    elif board_info.revision:
        hw_version = board_info.revision

    return DeviceInfo(
        identifiers={(DOMAIN, entry_id)},
        manufacturer="Raspberry Pi",
        name="Raspberry Pi",
        model=board_info.model,
        model_id=board_info.processor,
        hw_version=hw_version,
        serial_number=board_info.serial_number,
        sw_version=board_info.kernel_version,
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RpiPowerNGConfigEntry,
) -> bool:
    """Set up Raspberry Pi Power Supply Checker NG from a config entry."""
    client = await hass.async_add_executor_job(new_under_voltage)
    if client is None:
        raise ConfigEntryError(
            translation_domain=DOMAIN,
            translation_key="under_voltage_not_supported",
        )

    try:
        initial_under_voltage = await hass.async_add_executor_job(client.get)
    except OSError as err:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="initial_read_failed",
            translation_placeholders={"error": str(err)},
        ) from err

    supports_push = client.supports_push
    initial_throttled = await hass.async_add_executor_job(safe_get_throttled_status)
    throttled_coordinator: RpiThrottledCoordinator | None = None
    if initial_throttled is not None:
        throttled_coordinator = RpiThrottledCoordinator(hass, entry)
        throttled_coordinator.async_set_updated_data(initial_throttled)

    board_info = await hass.async_add_executor_job(get_board_info)

    hardware_coordinator = RpiHardwareCoordinator(hass, entry)
    await hardware_coordinator.async_config_entry_first_refresh()

    entry.runtime_data = RpiPowerRuntimeData(
        client=client,
        initial_under_voltage=initial_under_voltage,
        supports_push=supports_push,
        throttled_coordinator=throttled_coordinator,
        board_info=board_info,
        hardware_coordinator=hardware_coordinator,
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(
    hass: HomeAssistant,
    entry: RpiPowerNGConfigEntry,
) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(
    hass: HomeAssistant,
    entry: RpiPowerNGConfigEntry,  # noqa: ARG001
) -> None:
    """Remove a config entry and clean up persistent repair issues."""
    ir.async_delete_issue(hass, DOMAIN, ISSUE_UNDER_VOLTAGE)
