"""Tests for Raspberry Pi Power Supply Checker NG setup and lifecycle."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from pytest_homeassistant_custom_component.common import MockConfigEntry
import rpi_bad_power
from rpi_bad_power import ThrottledStatus

from custom_components.rpi_power_ng import (
    safe_get_board_info,
    safe_get_hardware_metrics,
    safe_get_throttled_status,
)
from custom_components.rpi_power_ng.const import DOMAIN, ISSUE_UNDER_VOLTAGE, NAME
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import issue_registry as ir

from .conftest import FakeUnderVoltage, make_error, patch_new_under_voltage

if TYPE_CHECKING:
    import pytest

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


async def test_setup_warns_when_legacy_package_shadows(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test warning logged if legacy rpi-bad-power==0.1.0 shadows rpi-bad-power-ng."""
    client = FakeUnderVoltage(values=[False], supports_push=False)
    patch_new_under_voltage(monkeypatch, lambda: client)
    monkeypatch.delattr(rpi_bad_power, "__version__")
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_throttled_status", lambda: None
    )

    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)

    with caplog.at_level(logging.WARNING):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert "Detected legacy rpi-bad-power shadowing rpi-bad-power-ng" in caplog.text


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
    """Test safe_get_throttled_status handles missing, valid, and failing readers."""
    sample = ThrottledStatus.from_int(0x50005)
    monkeypatch.setattr(rpi_bad_power, "get_throttled_status", lambda: sample)
    assert safe_get_throttled_status() == sample

    def _fail() -> ThrottledStatus | None:
        raise make_error("permission denied")

    monkeypatch.setattr(rpi_bad_power, "get_throttled_status", _fail)
    assert safe_get_throttled_status() is None

    monkeypatch.delattr(rpi_bad_power, "get_throttled_status")
    assert safe_get_throttled_status() is None


def test_safe_board_and_hardware_helpers_handle_legacy_library(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test safe_get_board_info and safe_get_hardware_metrics when shadowed."""
    from rpi_bad_power import BoardInfo, HardwareMetrics

    sample_board = BoardInfo(model="Pi 5")
    sample_hw = HardwareMetrics(cpu_temperature_c=50.0)
    monkeypatch.setattr(rpi_bad_power, "get_board_info", lambda: sample_board)
    monkeypatch.setattr(rpi_bad_power, "get_hardware_metrics", lambda: sample_hw)
    assert safe_get_board_info() == sample_board
    assert safe_get_hardware_metrics() == sample_hw

    monkeypatch.delattr(rpi_bad_power, "get_board_info")
    monkeypatch.delattr(rpi_bad_power, "get_hardware_metrics")
    assert safe_get_board_info() == BoardInfo()
    assert safe_get_hardware_metrics() == HardwareMetrics()
