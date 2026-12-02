"""Tests for Raspberry Pi Power Supply Checker NG hardware diagnostic sensors."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pytest_homeassistant_custom_component.common import MockConfigEntry
from rpi_bad_power import (
    BoardInfo,
    CpuFrequencyStatus,
    FanStatus,
    HardwareMetrics,
    NvmeThermalStatus,
)

from custom_components.rpi_power_ng.const import DOMAIN, NAME
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .conftest import FakeUnderVoltage, patch_new_under_voltage

if TYPE_CHECKING:
    import pytest

    from homeassistant.core import HomeAssistant


async def test_all_rpi5_hardware_sensors_and_device_info(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test auto-discovery of all 5 Pi 5 hardware sensors and enriched DeviceInfo."""
    board = BoardInfo(
        model="Raspberry Pi 5 Model B Rev 1.0",
        revision="d04170",
        serial_number="1000000084f7b73c",
        kernel_version="6.18.59-haos-raspi",
        memory_mb=8192,
        manufacturer="Sony UK",
        processor="BCM2712",
        pcb_revision="1.0",
    )
    full_metrics = HardwareMetrics(
        cpu_temperature_c=48.5,
        rp1_temperature_c=58.96,
        fan=FanStatus(
            rpm=3509,
            pwm=75,
            pwm_percent=29.4,
            cooling_state=1,
            cooling_max_state=4,
        ),
        cpu_frequency=CpuFrequencyStatus(
            current_mhz=1900.0,
            min_mhz=1500.0,
            max_mhz=2400.0,
            governor="ondemand",
        ),
        nvme=NvmeThermalStatus(
            temperature_c=39.85,
            max_c=89.85,
            crit_c=94.85,
            alarm=False,
        ),
    )

    client = FakeUnderVoltage(values=[False], supports_push=False)
    patch_new_under_voltage(monkeypatch, lambda: client)
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_throttled_status", lambda: None
    )
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_board_info", lambda: board
    )
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_hardware_metrics",
        lambda: full_metrics,
    )

    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # Verify enriched DeviceInfo on device registry
    dev_reg = dr.async_get(hass)
    device = dev_reg.async_get_device_by_identifier(
        (DOMAIN, entry.entry_id), entry.entry_id
    )
    assert device is not None
    assert device.manufacturer == "Raspberry Pi"
    assert device.model == "Raspberry Pi 5 Model B Rev 1.0"
    assert device.hw_version == "Rev 1.0 (d04170)"
    assert device.serial_number == "1000000084f7b73c"
    assert device.sw_version == "6.18.59-haos-raspi"

    # Verify all 5 hardware sensors + 1 power binary sensor created
    ent_reg = er.async_get(hass)
    entries = er.async_entries_for_config_entry(ent_reg, entry.entry_id)
    assert len(entries) == 6

    cpu_temp = hass.states.get("sensor.raspberry_pi_cpu_temperature")
    assert cpu_temp is not None
    assert cpu_temp.state == "48.5"

    rp1_temp = hass.states.get("sensor.raspberry_pi_rp1_temperature")
    assert rp1_temp is not None
    assert rp1_temp.state == "58.96"

    fan = hass.states.get("sensor.raspberry_pi_cooling_fan_speed")
    assert fan is not None
    assert fan.state == "3509"
    assert fan.attributes["pwm"] == 75
    assert fan.attributes["pwm_percent"] == 29.4
    assert fan.attributes["cooling_state"] == 1
    assert fan.attributes["cooling_max_state"] == 4

    freq = hass.states.get("sensor.raspberry_pi_cpu_frequency")
    assert freq is not None
    assert freq.state == "1900.0"
    assert freq.attributes["min_mhz"] == 1500.0
    assert freq.attributes["max_mhz"] == 2400.0
    assert freq.attributes["governor"] == "ondemand"

    nvme = hass.states.get("sensor.raspberry_pi_nvme_temperature")
    assert nvme is not None
    assert nvme.state == "39.85"
    assert nvme.attributes["max_c"] == 89.85
    assert nvme.attributes["crit_c"] == 94.85
    assert nvme.attributes["alarm"] is False

    # Simulate a later poll where hardware metrics drop out -> sensors go unavailable
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_hardware_metrics",
        HardwareMetrics,
    )
    await entry.runtime_data.hardware_coordinator.async_refresh()
    await hass.async_block_till_done()

    for entity_id in (
        "sensor.raspberry_pi_cpu_temperature",
        "sensor.raspberry_pi_rp1_temperature",
        "sensor.raspberry_pi_cooling_fan_speed",
        "sensor.raspberry_pi_cpu_frequency",
        "sensor.raspberry_pi_nvme_temperature",
    ):
        state = hass.states.get(entity_id)
        assert state is not None
        assert state.state == STATE_UNAVAILABLE


async def test_sparse_hardware_attributes_and_raw_revision(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test sensors when optional attributes are None and revision is old-style."""
    board = BoardInfo(
        model="Raspberry Pi Model B",
        revision="000e",
        kernel_version="6.1.0",
    )
    sparse_metrics = HardwareMetrics(
        fan=FanStatus(rpm=1500),
        cpu_frequency=CpuFrequencyStatus(current_mhz=1200.0),
        nvme=NvmeThermalStatus(temperature_c=42.0),
    )

    client = FakeUnderVoltage(values=[False], supports_push=False)
    patch_new_under_voltage(monkeypatch, lambda: client)
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_throttled_status", lambda: None
    )
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_board_info", lambda: board
    )
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_hardware_metrics",
        lambda: sparse_metrics,
    )

    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    dev_reg = dr.async_get(hass)
    device = dev_reg.async_get_device_by_identifier(
        (DOMAIN, entry.entry_id), entry.entry_id
    )
    assert device is not None
    assert device.hw_version == "000e"

    # CPU & RP1 absent -> not created
    assert hass.states.get("sensor.raspberry_pi_cpu_temperature") is None
    assert hass.states.get("sensor.raspberry_pi_rp1_temperature") is None

    fan = hass.states.get("sensor.raspberry_pi_cooling_fan_speed")
    assert fan is not None
    assert fan.state == "1500"
    assert "pwm" not in fan.attributes
