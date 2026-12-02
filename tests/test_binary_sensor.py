"""Tests for Raspberry Pi Power Supply Checker NG binary sensors."""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

from pytest_homeassistant_custom_component.common import MockConfigEntry
import rpi_bad_power
from rpi_bad_power import ThrottledStatus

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
    """Test real-time push transitions, logs, and repair issue creation."""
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

    issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_UNDER_VOLTAGE)
    assert issue is not None
    assert issue.translation_key == ISSUE_UNDER_VOLTAGE
    assert issue.is_fixable is True
    assert issue.is_persistent is True
    assert DESCRIPTION_UNDER_VOLTAGE in caplog.text
    assert DESCRIPTION_NORMALIZED in caplog.text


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


async def test_push_watcher_recovers_from_transient_os_error(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test watcher marks unavailable on OSError, retries, and recovers."""
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.binary_sensor.WATCHER_RETRY_DELAY", 0.0
    )
    client = FakeUnderVoltage(
        values=[False, make_error("still busy"), True],
        supports_push=True,
        watch_streams=[[make_error("sysfs reset")], [make_error("retry error")], []],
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


async def test_throttled_diagnostic_sensors(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test optional get_throttled binary sensors and error handling."""
    assert await async_setup_component(hass, "homeassistant", {})
    initial = ThrottledStatus.from_int(0x50006)
    updated = ThrottledStatus.from_int(0x80008)
    responses: list[ThrottledStatus | BaseException | None] = [
        updated,
        make_error("read failed"),
        make_error("read failed again"),
        None,
    ]

    def _read_throttled() -> ThrottledStatus | None:
        item = responses.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item

    client = FakeUnderVoltage(values=[False], supports_push=False)
    patch_new_under_voltage(monkeypatch, lambda: client)
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_throttled_status", lambda: initial
    )
    monkeypatch.setattr(rpi_bad_power, "get_throttled_status", _read_throttled)

    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    entity_reg = er.async_get(hass)
    entries = er.async_entries_for_config_entry(entity_reg, entry.entry_id)
    assert len(entries) == 4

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

    # Poll updated status (soft_temp active)
    await hass.services.async_call(
        "homeassistant",
        "update_entity",
        {"entity_id": "binary_sensor.raspberry_pi_soft_temperature_limit"},
        blocking=True,
    )
    soft_temp = hass.states.get("binary_sensor.raspberry_pi_soft_temperature_limit")
    assert soft_temp is not None
    assert soft_temp.state == STATE_ON
    assert soft_temp.attributes["occurred_since_boot"] is True

    # Poll OSError -> unavailable (twice to test already-unavailable branch)
    for _ in range(2):
        await hass.services.async_call(
            "homeassistant",
            "update_entity",
            {"entity_id": "binary_sensor.raspberry_pi_soft_temperature_limit"},
            blocking=True,
        )
        soft_temp = hass.states.get("binary_sensor.raspberry_pi_soft_temperature_limit")
        assert soft_temp is not None
        assert soft_temp.state == STATE_UNAVAILABLE

    # Poll None -> unavailable
    await hass.services.async_call(
        "homeassistant",
        "update_entity",
        {"entity_id": "binary_sensor.raspberry_pi_soft_temperature_limit"},
        blocking=True,
    )
    soft_temp = hass.states.get("binary_sensor.raspberry_pi_soft_temperature_limit")
    assert soft_temp is not None
    assert soft_temp.state == STATE_UNAVAILABLE

    # Missing library reader -> unavailable
    monkeypatch.delattr(rpi_bad_power, "get_throttled_status")
    await hass.services.async_call(
        "homeassistant",
        "update_entity",
        {"entity_id": "binary_sensor.raspberry_pi_throttled"},
        blocking=True,
    )
    throttled = hass.states.get("binary_sensor.raspberry_pi_throttled")
    assert throttled is not None
    assert throttled.state == STATE_UNAVAILABLE
