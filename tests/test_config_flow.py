"""Tests for the Raspberry Pi Power Supply Checker NG config flow."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.rpi_power_ng.const import DOMAIN, NAME
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType

from .conftest import FakeUnderVoltage, patch_new_under_voltage

if TYPE_CHECKING:
    import pytest

    from homeassistant.core import HomeAssistant


async def test_user_flow_success(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test creating a config entry on supported hardware."""
    patch_new_under_voltage(monkeypatch, lambda: FakeUnderVoltage())
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.safe_get_throttled_status", lambda: None
    )

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result2 = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={}
    )
    await hass.async_block_till_done()

    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["title"] == NAME
    assert result2["data"] == {}


async def test_user_flow_unsupported_hardware(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test aborting when the host lacks Raspberry Pi power sysfs support."""
    patch_new_under_voltage(monkeypatch, lambda: None)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_devices_found"


async def test_user_flow_single_instance(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test aborting when an entry is already configured."""
    patch_new_under_voltage(monkeypatch, lambda: FakeUnderVoltage())
    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"
