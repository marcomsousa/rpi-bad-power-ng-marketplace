"""Diagnostics support for Raspberry Pi Power Supply Checker NG."""

from __future__ import annotations

from dataclasses import asdict
from typing import TYPE_CHECKING, Any

import rpi_bad_power_ng
from rpi_bad_power_ng import (
    UNDERVOLTAGE_STICKY_BIT,
    UnderVoltageLegacy,
    get_hardware_metrics,
)

from homeassistant.components.diagnostics import async_redact_data

from . import RpiPowerNGConfigEntry, safe_get_throttled_status

if TYPE_CHECKING:
    from rpi_bad_power_ng import ThrottledStatus

    from homeassistant.core import HomeAssistant

TO_REDACT: set[str] = {"serial_number"}


def _read_diagnostics(entry: RpiPowerNGConfigEntry) -> dict[str, Any]:
    """Collect live diagnostics from the sysfs reader in an executor thread."""
    runtime_data = entry.runtime_data
    client = runtime_data.client

    sysfs_path: str | None = None
    if hasattr(client, "alarm_path"):
        sysfs_path = str(client.alarm_path)
    elif hasattr(client, "throttled_path"):
        sysfs_path = str(client.throttled_path)

    under_voltage: bool | None = None
    under_voltage_error: str | None = None
    throttled: ThrottledStatus | None = None

    if isinstance(client, UnderVoltageLegacy):
        try:
            throttled = client.get_throttled_status()
            under_voltage = (
                throttled.raw & UNDERVOLTAGE_STICKY_BIT
            ) == UNDERVOLTAGE_STICKY_BIT
        except OSError as err:
            under_voltage_error = str(err)
    else:
        try:
            under_voltage = client.get()
        except OSError as err:
            under_voltage_error = str(err)
        throttled = safe_get_throttled_status()

    throttled_data: dict[str, Any] | None = None
    if throttled is not None:
        throttled_data = {
            **asdict(throttled),
            "raw_hex": hex(throttled.raw),
            "any_active": throttled.any_active,
            "any_occurred": throttled.any_occurred,
        }

    hardware = get_hardware_metrics()

    return {
        "library_version": rpi_bad_power_ng.__version__,
        "reader_type": type(client).__name__,
        "supports_push": runtime_data.supports_push,
        "sysfs_path": sysfs_path,
        "under_voltage": under_voltage,
        "under_voltage_error": under_voltage_error,
        "throttled_status": throttled_data,
        "board_info": asdict(runtime_data.board_info),
        "hardware_metrics": asdict(hardware),
        "hardware_coordinator_last_update_success": (
            runtime_data.hardware_coordinator.last_update_success
        ),
    }


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: RpiPowerNGConfigEntry,
) -> dict[str, Any]:
    """Return redacted diagnostics for a config entry."""
    data = await hass.async_add_executor_job(_read_diagnostics, entry)
    return dict(async_redact_data(data, TO_REDACT))
