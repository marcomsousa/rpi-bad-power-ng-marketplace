"""Tests for Raspberry Pi Power Supply Checker NG binary sensors."""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

from pytest_homeassistant_custom_component.common import MockConfigEntry
from rpi_bad_power_ng import HardwareMetrics, NvmeThermalStatus, ThrottledStatus

from custom_components.rpi_power_ng.const import (
    DESCRIPTION_NORMALIZED,
    DESCRIPTION_UNDER_VOLTAGE,
    DOMAIN,
    ISSUE_UNDER_VOLTAGE,
    NAME,
)
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.setup import async_setup_component

from .conftest import (
    BlockingAsyncWatcher,
    FakeUnderVoltage,
    make_error,
    patch_new_under_voltage,
)

if TYPE_CHECKING:
    import pytest

    from homeassistant.core import HomeAssistant


async def test_push_mode_events_and_repair_issue(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test real-time push transitions, emit_initial=True, and update_entity guard."""
    assert await async_setup_component(hass, "homeassistant", {})
    client = FakeUnderVoltage(
        values=[False],
        supports_push=True,
        watch_streams=[[True, False]],
    )
    patch_new_under_voltage(monkeypatch, lambda: client)
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_throttled_status", lambda: None
    )

    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)

    with caplog.at_level(logging.DEBUG):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)

    state = hass.states.get("binary_sensor.raspberry_pi_power_status")
    assert state is not None
    assert state.state == STATE_OFF
    assert state.attributes["monitoring_mode"] == "push"
    assert client.emit_initial_args == [True]
    # Only the initial setup read ran; push events did not trigger extra get() calls.
    assert client.get_calls == 1

    issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_UNDER_VOLTAGE)
    assert issue is not None
    assert issue.translation_key == ISSUE_UNDER_VOLTAGE
    assert issue.is_fixable is True
    assert issue.is_persistent is True
    assert DESCRIPTION_UNDER_VOLTAGE in caplog.text
    assert DESCRIPTION_NORMALIZED in caplog.text


async def test_push_mode_update_entity_is_ignored_while_watcher_active(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ensure homeassistant.update_entity does not race with an active push watcher."""
    assert await async_setup_component(hass, "homeassistant", {})
    watcher = BlockingAsyncWatcher()
    client = FakeUnderVoltage(values=[False], supports_push=True)
    monkeypatch.setattr(
        client,
        "async_watch",
        lambda *, emit_initial=True: watcher,  # noqa: ARG005
    )
    patch_new_under_voltage(monkeypatch, lambda: client)
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_throttled_status", lambda: None
    )

    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await asyncio.wait_for(watcher.entered.wait(), timeout=2.0)
    assert client.get_calls == 1

    await hass.services.async_call(
        "homeassistant",
        "update_entity",
        {"entity_id": "binary_sensor.raspberry_pi_power_status"},
        blocking=True,
    )
    # Guarded async_update skips executor polling while _watch_task is running.
    assert client.get_calls == 1

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_startup_normal_does_not_log_normalized(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test normal startup does not emit a misleading 'Voltage normalized' log."""
    client = FakeUnderVoltage(values=[False], supports_push=False)
    patch_new_under_voltage(monkeypatch, lambda: client)
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_throttled_status", lambda: None
    )

    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)

    with caplog.at_level(logging.DEBUG):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    state = hass.states.get("binary_sensor.raspberry_pi_power_status")
    assert state is not None
    assert state.state == STATE_OFF
    assert state.attributes["monitoring_mode"] == "polling"
    assert DESCRIPTION_NORMALIZED not in caplog.text


async def test_push_watcher_recovers_with_exponential_backoff(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test watcher marks unavailable on OSError, backs off, and recovers."""
    sleep_delays: list[float] = []
    orig_sleep = asyncio.sleep

    async def _fake_sleep(delay: float) -> None:
        if delay > 0:
            sleep_delays.append(delay)
        await orig_sleep(0)

    monkeypatch.setattr(
        "custom_components.rpi_power_ng.binary_sensor.asyncio.sleep", _fake_sleep
    )
    client = FakeUnderVoltage(
        values=[False],
        supports_push=True,
        watch_streams=[
            [make_error("sysfs reset")],
            [make_error("retry error")],
            [True],
        ],
    )
    patch_new_under_voltage(monkeypatch, lambda: client)
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_throttled_status", lambda: None
    )

    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)

    with caplog.at_level(logging.WARNING):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)

    state = hass.states.get("binary_sensor.raspberry_pi_power_status")
    assert state is not None
    assert state.state == STATE_ON
    assert sleep_delays == [5.0, 10.0]
    assert "Lost Raspberry Pi power monitor stream" in caplog.text


async def test_push_watcher_cancelled_cleanly_on_unload(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test unloading cancels the blocking push watcher cleanly."""
    watcher = BlockingAsyncWatcher()
    client = FakeUnderVoltage(values=[False], supports_push=True)
    monkeypatch.setattr(
        client,
        "async_watch",
        lambda *, emit_initial=True: watcher,  # noqa: ARG005
    )
    patch_new_under_voltage(monkeypatch, lambda: client)
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_throttled_status", lambda: None
    )

    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await asyncio.wait_for(watcher.entered.wait(), timeout=2.0)

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()

    assert watcher.cancelled is True
    assert watcher.closed is True


async def test_polling_fallback_updates_and_handles_errors(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test polling mode transitions through problem, error, and recovery."""
    assert await async_setup_component(hass, "homeassistant", {})
    client = FakeUnderVoltage(
        values=[
            False,
            True,
            make_error("io error"),
            make_error("still failing"),
            False,
        ],
        supports_push=False,
    )
    patch_new_under_voltage(monkeypatch, lambda: client)
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_throttled_status", lambda: None
    )

    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    entity_id = "binary_sensor.raspberry_pi_power_status"
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == STATE_OFF

    await hass.services.async_call(
        "homeassistant",
        "update_entity",
        {"entity_id": entity_id},
        blocking=True,
    )
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == STATE_ON

    for _ in range(2):
        await hass.services.async_call(
            "homeassistant",
            "update_entity",
            {"entity_id": entity_id},
            blocking=True,
        )
        state = hass.states.get(entity_id)
        assert state is not None
        assert state.state == STATE_UNAVAILABLE

    await hass.services.async_call(
        "homeassistant",
        "update_entity",
        {"entity_id": entity_id},
        blocking=True,
    )
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == STATE_OFF


async def test_throttled_diagnostic_sensors_shared_coordinator(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test shared RpiThrottledCoordinator reads once across all 3 sensors."""
    initial = ThrottledStatus.from_int(0x50006)
    updated = ThrottledStatus.from_int(0x80008)
    responses: list[ThrottledStatus | BaseException | None] = [
        updated,
        make_error("read failed"),
        None,
    ]
    read_count = 0

    def _read_throttled() -> ThrottledStatus | None:
        nonlocal read_count
        read_count += 1
        item = responses.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item

    client = FakeUnderVoltage(values=[False], supports_push=False)
    patch_new_under_voltage(monkeypatch, lambda: client)
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_throttled_status", lambda: initial
    )
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.get_throttled_status", _read_throttled
    )

    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    entity_reg = er.async_get(hass)
    entries = er.async_entries_for_config_entry(entity_reg, entry.entry_id)
    assert len(entries) == 4
    assert read_count == 0

    capped = hass.states.get("binary_sensor.raspberry_pi_arm_frequency_capped")
    throttled = hass.states.get("binary_sensor.raspberry_pi_throttled")
    soft_temp = hass.states.get("binary_sensor.raspberry_pi_soft_temperature_limit")
    assert capped is not None
    assert capped.state == STATE_ON
    assert throttled is not None
    assert throttled.state == STATE_ON
    assert throttled.attributes["occurred_since_boot"] is True
    assert soft_temp is not None
    assert soft_temp.state == STATE_OFF

    # One coordinator refresh updates all 3 sensors with a single sysfs read.
    coordinator = entry.runtime_data.throttled_coordinator
    assert coordinator is not None
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert read_count == 1

    soft_temp = hass.states.get("binary_sensor.raspberry_pi_soft_temperature_limit")
    assert soft_temp is not None
    assert soft_temp.state == STATE_ON
    assert soft_temp.attributes["occurred_since_boot"] is True

    # Coordinator OSError -> all 3 sensors become unavailable.
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert read_count == 2
    for entity_id in (
        "binary_sensor.raspberry_pi_arm_frequency_capped",
        "binary_sensor.raspberry_pi_throttled",
        "binary_sensor.raspberry_pi_soft_temperature_limit",
    ):
        state = hass.states.get(entity_id)
        assert state is not None
        assert state.state == STATE_UNAVAILABLE

    # Coordinator None -> stays unavailable.
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert read_count == 3
    throttled = hass.states.get("binary_sensor.raspberry_pi_throttled")
    assert throttled is not None
    assert throttled.state == STATE_UNAVAILABLE


async def test_nvme_thermal_alarm_binary_sensor(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test NVMe thermal alarm binary sensor state transitions and unavailability."""
    metrics_sequence = [
        HardwareMetrics(
            nvme=NvmeThermalStatus(
                temperature_c=40.0, max_c=85.0, crit_c=90.0, alarm=False
            )
        ),
        HardwareMetrics(
            nvme=NvmeThermalStatus(
                temperature_c=91.0, max_c=85.0, crit_c=90.0, alarm=True
            )
        ),
        HardwareMetrics(),
    ]

    client = FakeUnderVoltage(values=[False], supports_push=False)
    patch_new_under_voltage(monkeypatch, lambda: client)
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_throttled_status", lambda: None
    )
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.get_hardware_metrics",
        lambda: metrics_sequence.pop(0),
    )

    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    entity_id = "binary_sensor.raspberry_pi_nvme_thermal_alarm"
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == STATE_OFF

    await entry.runtime_data.hardware_coordinator.async_refresh()
    await hass.async_block_till_done()
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == STATE_ON

    await entry.runtime_data.hardware_coordinator.async_refresh()
    await hass.async_block_till_done()
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == STATE_UNAVAILABLE
