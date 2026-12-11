"""Tests for Raspberry Pi Power Supply Checker NG setup and lifecycle."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from rpi_bad_power_ng import BoardInfo, ThrottledStatus

from custom_components.rpi_power_ng import (
    RpiThrottledCoordinator,
    build_device_info,
    safe_get_throttled_status,
)
from custom_components.rpi_power_ng.const import DOMAIN, ISSUE_UNDER_VOLTAGE, NAME
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import UpdateFailed

from .conftest import FakeUnderVoltage, make_error, patch_new_under_voltage

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


async def test_setup_and_unload_entry(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test setting up and unloading a config entry."""
    client = FakeUnderVoltage(values=[False], supports_push=False)
    patch_new_under_voltage(monkeypatch, lambda: client)
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_throttled_status", lambda: None
    )

    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data.client is client
    assert entry.runtime_data.supports_push is False
    assert entry.runtime_data.throttled_coordinator is None

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    reloaded = hass.config_entries.async_get_entry(entry.entry_id)
    assert reloaded is not None
    assert reloaded.state is ConfigEntryState.NOT_LOADED


async def test_setup_unsupported_hardware(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test setup fails permanently when hardware is unsupported."""
    patch_new_under_voltage(monkeypatch, lambda: None)

    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)

    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR


async def test_setup_initial_read_error_retries(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test transient OSError on initial read triggers ConfigEntryNotReady."""
    client = FakeUnderVoltage(values=[make_error("transient I/O")])
    patch_new_under_voltage(monkeypatch, lambda: client)

    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)

    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_remove_entry_cleans_up_issue(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test removing the config entry deletes any persistent under-voltage issue."""
    client = FakeUnderVoltage(values=[True], supports_push=False)
    patch_new_under_voltage(monkeypatch, lambda: client)
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_throttled_status", lambda: None
    )

    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    issue_reg = ir.async_get(hass)
    assert issue_reg.async_get_issue(DOMAIN, ISSUE_UNDER_VOLTAGE) is not None

    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()

    assert issue_reg.async_get_issue(DOMAIN, ISSUE_UNDER_VOLTAGE) is None


def test_safe_get_throttled_status_variants(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test safe_get_throttled_status handles valid, missing, and failing readers."""
    sample = ThrottledStatus.from_int(0x50005)
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.get_throttled_status", lambda: sample
    )
    assert safe_get_throttled_status() == sample

    def _fail() -> ThrottledStatus | None:
        raise make_error("permission denied")

    monkeypatch.setattr("custom_components.rpi_power_ng.get_throttled_status", _fail)
    assert safe_get_throttled_status() is None

    monkeypatch.setattr(
        "custom_components.rpi_power_ng.get_throttled_status", lambda: None
    )
    assert safe_get_throttled_status() is None


async def test_throttled_coordinator_error_paths(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test RpiThrottledCoordinator raises UpdateFailed on OSError or None."""
    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)
    coordinator = RpiThrottledCoordinator(hass, entry)

    def _fail() -> ThrottledStatus | None:
        raise make_error("sysfs read error")

    monkeypatch.setattr("custom_components.rpi_power_ng.get_throttled_status", _fail)
    with pytest.raises(UpdateFailed, match="Failed to read Raspberry Pi throttled"):
        await coordinator._async_update_data()

    monkeypatch.setattr(
        "custom_components.rpi_power_ng.get_throttled_status", lambda: None
    )
    with pytest.raises(UpdateFailed, match="get_throttled sysfs file is unavailable"):
        await coordinator._async_update_data()


def test_build_device_info_populates_model_id() -> None:
    """Test build_device_info sets model_id from decoded SoC processor."""
    board = BoardInfo(
        model="Raspberry Pi 5 Model B Rev 1.0",
        revision="d04170",
        serial_number="1000000084f7b73c",
        kernel_version="6.18.59-haos-raspi",
        processor="BCM2712",
        pcb_revision="1.0",
    )
    info = build_device_info("entry_1", board)
    assert info["model_id"] == "BCM2712"
    assert info["hw_version"] == "Rev 1.0 (d04170)"
