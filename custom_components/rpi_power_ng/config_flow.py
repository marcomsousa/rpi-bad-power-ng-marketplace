"""Config flow for Raspberry Pi Power Supply Checker NG."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from rpi_bad_power_ng import new_under_voltage

from homeassistant.config_entries import ConfigFlow

from .const import DOMAIN, NAME

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigFlowResult


class RpiPowerNGConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Raspberry Pi Power Supply Checker NG."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        under_voltage = await self.hass.async_add_executor_job(new_under_voltage)
        if under_voltage is None:
            return self.async_abort(reason="no_devices_found")

        if user_input is not None:
            return self.async_create_entry(title=NAME, data={})

        return self.async_show_form(step_id="user")
