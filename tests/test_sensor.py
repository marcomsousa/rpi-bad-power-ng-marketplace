"""Tests for Raspberry Pi Power Supply Checker NG hardware diagnostic sensors."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pytest_homeassistant_custom_component.common import MockConfigEntry
from rpi_bad_power_ng import (
    BoardInfo,
    CpuFrequencyStatus,
    FanStatus,
    HardwareMetrics,
    NvmeThermalStatus,
)

from custom_components.rpi_power_ng.const import DOMAIN, NAME
from custom_components.rpi_power_ng.sensor import (
    _cpu_freq_attrs,
    _fan_attrs,
    _fan_pwm_attrs,
    _nvme_attrs,
)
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
    """Test auto-discovery of Pi 5 hardware sensors, PSU max current & DeviceInfo."""
    board = BoardInfo(
        model="Raspberry Pi 5 Model B Rev 1.0",
        revision="d04170",
        serial_number="1000000084f7b73c",
        kernel_version="6.18.59-haos-raspi",
        memory_mb=8192,
        manufacturer="Sony UK",
        processor="BCM2712",
        pcb_revision="1.0",
        psu_max_current_ma=5000,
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
    monkeypatch.setattr("custom_components.rpi_power_ng.get_board_info", lambda: board)
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.get_hardware_metrics",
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
    assert device.model_id == "BCM2712"
    assert device.hw_version == "Rev 1.0 (d04170)"
    assert device.serial_number == "1000000084f7b73c"
    assert device.sw_version == "6.18.59-haos-raspi"

    # Verify 6 hardware sensors + PSU max current + 1 power + 1 NVMe alarm = 9 entities
    ent_reg = er.async_get(hass)
    entries = er.async_entries_for_config_entry(ent_reg, entry.entry_id)
    assert len(entries) == 9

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

    fan_pwm = hass.states.get("sensor.raspberry_pi_cooling_fan_duty_cycle")
    assert fan_pwm is not None
    assert fan_pwm.state == "29.4"
    assert fan_pwm.attributes["pwm"] == 75
    assert fan_pwm.attributes["cooling_state"] == 1
    assert fan_pwm.attributes["cooling_max_state"] == 4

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

    psu_current = hass.states.get("sensor.raspberry_pi_power_supply_max_current")
    assert psu_current is not None
    # HA converts native mA (5000) to suggested unit A (5.0).
    assert float(psu_current.state) == 5.0

    # Simulate a later poll where hardware metrics drop out -> sensors go unavailable
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.get_hardware_metrics",
        HardwareMetrics,
    )
    await entry.runtime_data.hardware_coordinator.async_refresh()
    await hass.async_block_till_done()

    for entity_id in (
        "sensor.raspberry_pi_cpu_temperature",
        "sensor.raspberry_pi_rp1_temperature",
        "sensor.raspberry_pi_cooling_fan_speed",
        "sensor.raspberry_pi_cooling_fan_duty_cycle",
        "sensor.raspberry_pi_cpu_frequency",
        "sensor.raspberry_pi_nvme_temperature",
    ):
        state = hass.states.get(entity_id)
        assert state is not None
        assert state.state == STATE_UNAVAILABLE


async def test_sparse_hardware_poe_fan_and_raw_revision(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test PoE HAT fan without RPM, sparse attributes, and raw revision."""
    board = BoardInfo(
        model="Raspberry Pi Model B",
        revision="000e",
        kernel_version="6.1.0",
    )
    sparse_metrics = HardwareMetrics(
        fan=FanStatus(rpm=None, pwm=128, pwm_percent=50.2),
        cpu_frequency=CpuFrequencyStatus(current_mhz=1200.0),
        nvme=NvmeThermalStatus(temperature_c=42.0),
    )

    client = FakeUnderVoltage(values=[False], supports_push=False)
    patch_new_under_voltage(monkeypatch, lambda: client)
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_throttled_status", lambda: None
    )
    monkeypatch.setattr("custom_components.rpi_power_ng.get_board_info", lambda: board)
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.get_hardware_metrics",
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

    # CPU, RP1, fan RPM, NVMe alarm & PSU max current absent -> not created
    assert hass.states.get("sensor.raspberry_pi_cpu_temperature") is None
    assert hass.states.get("sensor.raspberry_pi_rp1_temperature") is None
    assert hass.states.get("sensor.raspberry_pi_cooling_fan_speed") is None
    assert hass.states.get("binary_sensor.raspberry_pi_nvme_thermal_alarm") is None
    assert hass.states.get("sensor.raspberry_pi_power_supply_max_current") is None

    # PWM duty cycle sensor IS created even without tachometer RPM
    fan_pwm = hass.states.get("sensor.raspberry_pi_cooling_fan_duty_cycle")
    assert fan_pwm is not None
    assert fan_pwm.state == "50.2"
    assert fan_pwm.attributes["pwm"] == 128
    assert "cooling_state" not in fan_pwm.attributes


def test_attr_helpers_handle_none_substructures() -> None:
    """Ensure attribute extractors return empty dicts when metrics are None."""
    empty = HardwareMetrics()
    assert _fan_attrs(empty) == {}
    assert _fan_pwm_attrs(empty) == {}
    assert _cpu_freq_attrs(empty) == {}
    assert _nvme_attrs(empty) == {}
    assert _fan_attrs(HardwareMetrics(fan=FanStatus(rpm=1500))) == {}
    assert _fan_pwm_attrs(HardwareMetrics(fan=FanStatus(pwm_percent=50.0))) == {}
