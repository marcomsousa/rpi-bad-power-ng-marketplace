"""Tests for Raspberry Pi Power Supply Checker NG diagnostics."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pytest_homeassistant_custom_component.common import MockConfigEntry
from rpi_bad_power import ThrottledStatus, UnderVoltageLegacy, UnderVoltageNew

from custom_components.rpi_power_ng.const import DOMAIN, NAME
from custom_components.rpi_power_ng.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .conftest import FakeUnderVoltage, make_error, patch_new_under_voltage

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from homeassistant.core import HomeAssistant


async def test_diagnostics_hwmon_reader(
    hass: HomeAssistant,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test diagnostics with a real UnderVoltageNew hwmon sysfs file."""
    hwmon_dir = tmp_path / "hwmon0"
    hwmon_dir.mkdir()
    (hwmon_dir / "name").write_text("rpi_volt\n", encoding="utf-8")
    (hwmon_dir / "in0_lcrit_alarm").write_text("0\n", encoding="utf-8")

    client = UnderVoltageNew(hwmon_dir)
    monkeypatch.setattr(UnderVoltageNew, "supports_push", property(lambda _self: False))
    patch_new_under_voltage(monkeypatch, lambda: client)
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_throttled_status", lambda: None
    )

    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["reader_type"] == "UnderVoltageNew"
    assert result["sysfs_path"] == str(hwmon_dir / "in0_lcrit_alarm")
    assert result["under_voltage"] is False
    assert result["under_voltage_error"] is None
    assert result["throttled_status"] is None


async def test_diagnostics_legacy_reader_and_throttled(
    hass: HomeAssistant,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test diagnostics with a real UnderVoltageLegacy sysfs file and bitmask."""
    throttled_file = tmp_path / "get_throttled"
    throttled_file.write_text("50005\n", encoding="utf-8")

    client = UnderVoltageLegacy(throttled_file)
    sample = ThrottledStatus.from_hex("50005")
    patch_new_under_voltage(monkeypatch, lambda: client)
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_throttled_status", lambda: sample
    )
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.diagnostics.safe_get_throttled_status",
        lambda: sample,
    )

    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["reader_type"] == "UnderVoltageLegacy"
    assert result["sysfs_path"] == str(throttled_file)
    assert result["under_voltage"] is True
    assert result["throttled_status"]["raw_hex"] == "0x50005"
    assert result["throttled_status"]["any_active"] is True
    assert result["throttled_status"]["any_occurred"] is True


async def test_diagnostics_handles_live_read_error(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test diagnostics records under_voltage_error instead of raising on OSError."""
    client = FakeUnderVoltage(
        values=[False, make_error("sysfs gone")],
        supports_push=False,
    )
    patch_new_under_voltage(monkeypatch, lambda: client)
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_throttled_status", lambda: None
    )
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.diagnostics.safe_get_throttled_status",
        lambda: None,
    )

    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["under_voltage"] is None
    assert "sysfs gone" in result["under_voltage_error"]


async def test_diagnostics_redacts_serial_number_and_includes_hardware(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test diagnostics redacts serial_number and includes board/hardware metrics."""
    from rpi_bad_power import BoardInfo, HardwareMetrics

    board = BoardInfo(
        model="Raspberry Pi 5 Model B Rev 1.0",
        revision="d04170",
        serial_number="10000000secret99",
        kernel_version="6.18.59-haos-raspi",
        memory_mb=8192,
        manufacturer="Sony UK",
        processor="BCM2712",
        pcb_revision="1.0",
    )
    hw = HardwareMetrics(cpu_temperature_c=48.5, rp1_temperature_c=59.0)

    client = FakeUnderVoltage(values=[False], supports_push=False)
    patch_new_under_voltage(monkeypatch, lambda: client)
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_throttled_status", lambda: None
    )
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.diagnostics.safe_get_throttled_status",
        lambda: None,
    )
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_board_info", lambda: board
    )
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_hardware_metrics", lambda: hw
    )
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.diagnostics.safe_get_hardware_metrics",
        lambda: hw,
    )

    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["board_info"]["model"] == "Raspberry Pi 5 Model B Rev 1.0"
    assert result["board_info"]["serial_number"] == "**REDACTED**"
    assert result["hardware_metrics"]["cpu_temperature_c"] == 48.5
    assert result["hardware_metrics"]["rp1_temperature_c"] == 59.0
