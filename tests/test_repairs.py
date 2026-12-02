"""Tests for Raspberry Pi Power Supply Checker NG repair flows."""

from __future__ import annotations

from typing import TYPE_CHECKING

from custom_components.rpi_power_ng.const import ISSUE_UNDER_VOLTAGE
from custom_components.rpi_power_ng.repairs import (
    UnderVoltageRepairFlow,
    async_create_fix_flow,
)
from homeassistant.data_entry_flow import FlowResultType

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


async def test_under_voltage_repair_flow(hass: HomeAssistant) -> None:
    """Test the confirmation repair flow completes cleanly."""
    flow = await async_create_fix_flow(hass, ISSUE_UNDER_VOLTAGE, None)
    assert isinstance(flow, UnderVoltageRepairFlow)
    flow.hass = hass

    step1 = await flow.async_step_init()
    assert step1["type"] is FlowResultType.FORM
    assert step1["step_id"] == "confirm"

    step2 = await flow.async_step_confirm(user_input={})
    assert step2["type"] is FlowResultType.CREATE_ENTRY
    assert step2["data"] == {}
