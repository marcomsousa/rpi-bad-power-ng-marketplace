"""The Raspberry Pi Power Supply Checker NG integration."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import TYPE_CHECKING, Any

import rpi_bad_power
from rpi_bad_power import UnderVoltage, new_under_voltage

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN, ISSUE_UNDER_VOLTAGE

if TYPE_CHECKING:
    from rpi_bad_power import ThrottledStatus

    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR]


@dataclass(slots=True)
class RpiPowerRuntimeData:
    """Runtime data stored on the config entry."""

    client: UnderVoltage
    initial_under_voltage: bool
    supports_push: bool
    throttled_supported: bool
    initial_throttled: ThrottledStatus | None


type RpiPowerNGConfigEntry = ConfigEntry[RpiPowerRuntimeData]


def safe_get_throttled_status() -> ThrottledStatus | None:
    """Read decoded ``get_throttled`` bitmask if exposed by library and kernel."""
    reader: Any = getattr(rpi_bad_power, "get_throttled_status", None)
    if not callable(reader):
        return None
    try:
        result: ThrottledStatus | None = reader()
    except OSError as err:
        _LOGGER.debug("Failed to read get_throttled status: %s", err)
        return None
    return result


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RpiPowerNGConfigEntry,
) -> bool:
    """Set up Raspberry Pi Power Supply Checker NG from a config entry."""
    if getattr(rpi_bad_power, "__version__", None) is None:
        _LOGGER.warning(
            "Detected legacy rpi-bad-power shadowing rpi-bad-power-ng; "
            "remove the built-in Raspberry Pi Power Supply Checker (rpi_power) "
            "integration and restart Home Assistant to enable real-time push monitoring"
        )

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

    supports_push = bool(getattr(client, "supports_push", False))
    initial_throttled = await hass.async_add_executor_job(safe_get_throttled_status)

    entry.runtime_data = RpiPowerRuntimeData(
        client=client,
        initial_under_voltage=initial_under_voltage,
        supports_push=supports_push,
        throttled_supported=initial_throttled is not None,
        initial_throttled=initial_throttled,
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
