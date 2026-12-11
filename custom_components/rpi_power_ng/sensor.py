"""Hardware and thermal diagnostic sensors for Raspberry Pi Power Supply Checker NG."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    REVOLUTIONS_PER_MINUTE,
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfFrequency,
    UnitOfTemperature,
)
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import RpiHardwareCoordinator, RpiPowerNGConfigEntry, build_device_info

if TYPE_CHECKING:
    from collections.abc import Callable

    from rpi_bad_power_ng import HardwareMetrics

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback


@dataclass(frozen=True, kw_only=True)
class RpiHardwareSensorDescription(SensorEntityDescription):
    """Describes an auto-discovered Raspberry Pi sysfs diagnostic sensor."""

    available_fn: Callable[[HardwareMetrics], bool]
    value_fn: Callable[[HardwareMetrics], float | int | None]
    attrs_fn: Callable[[HardwareMetrics], dict[str, Any]] | None = None


def _fan_attrs(metrics: HardwareMetrics) -> dict[str, Any]:
    if metrics.fan is None:
        return {}
    attrs: dict[str, Any] = {}
    if metrics.fan.pwm is not None:
        attrs["pwm"] = metrics.fan.pwm
    if metrics.fan.pwm_percent is not None:
        attrs["pwm_percent"] = metrics.fan.pwm_percent
    if metrics.fan.cooling_state is not None:
        attrs["cooling_state"] = metrics.fan.cooling_state
    if metrics.fan.cooling_max_state is not None:
        attrs["cooling_max_state"] = metrics.fan.cooling_max_state
    return attrs


def _fan_pwm_attrs(metrics: HardwareMetrics) -> dict[str, Any]:
    if metrics.fan is None:
        return {}
    attrs: dict[str, Any] = {}
    if metrics.fan.pwm is not None:
        attrs["pwm"] = metrics.fan.pwm
    if metrics.fan.cooling_state is not None:
        attrs["cooling_state"] = metrics.fan.cooling_state
    if metrics.fan.cooling_max_state is not None:
        attrs["cooling_max_state"] = metrics.fan.cooling_max_state
    return attrs


def _cpu_freq_attrs(metrics: HardwareMetrics) -> dict[str, Any]:
    if metrics.cpu_frequency is None:
        return {}
    attrs: dict[str, Any] = {}
    if metrics.cpu_frequency.min_mhz is not None:
        attrs["min_mhz"] = metrics.cpu_frequency.min_mhz
    if metrics.cpu_frequency.max_mhz is not None:
        attrs["max_mhz"] = metrics.cpu_frequency.max_mhz
    if metrics.cpu_frequency.governor is not None:
        attrs["governor"] = metrics.cpu_frequency.governor
    return attrs


def _nvme_attrs(metrics: HardwareMetrics) -> dict[str, Any]:
    if metrics.nvme is None:
        return {}
    attrs: dict[str, Any] = {}
    if metrics.nvme.max_c is not None:
        attrs["max_c"] = metrics.nvme.max_c
    if metrics.nvme.crit_c is not None:
        attrs["crit_c"] = metrics.nvme.crit_c
    if metrics.nvme.alarm is not None:
        attrs["alarm"] = metrics.nvme.alarm
    return attrs


HARDWARE_SENSOR_DESCRIPTIONS: tuple[RpiHardwareSensorDescription, ...] = (
    RpiHardwareSensorDescription(
        key="cpu_temperature",
        translation_key="cpu_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=1,
        available_fn=lambda m: m.cpu_temperature_c is not None,
        value_fn=lambda m: m.cpu_temperature_c,
    ),
    RpiHardwareSensorDescription(
        key="rp1_temperature",
        translation_key="rp1_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=1,
        available_fn=lambda m: m.rp1_temperature_c is not None,
        value_fn=lambda m: m.rp1_temperature_c,
    ),
    RpiHardwareSensorDescription(
        key="fan_speed",
        translation_key="fan_speed",
        native_unit_of_measurement=REVOLUTIONS_PER_MINUTE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=0,
        available_fn=lambda m: m.fan is not None and m.fan.rpm is not None,
        value_fn=lambda m: m.fan.rpm if m.fan is not None else None,
        attrs_fn=_fan_attrs,
    ),
    RpiHardwareSensorDescription(
        key="fan_pwm",
        translation_key="fan_pwm",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=1,
        available_fn=lambda m: m.fan is not None and m.fan.pwm_percent is not None,
        value_fn=lambda m: m.fan.pwm_percent if m.fan is not None else None,
        attrs_fn=_fan_pwm_attrs,
    ),
    RpiHardwareSensorDescription(
        key="cpu_frequency",
        translation_key="cpu_frequency",
        device_class=SensorDeviceClass.FREQUENCY,
        native_unit_of_measurement=UnitOfFrequency.MEGAHERTZ,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=0,
        available_fn=lambda m: (
            m.cpu_frequency is not None and m.cpu_frequency.current_mhz is not None
        ),
        value_fn=lambda m: (
            m.cpu_frequency.current_mhz if m.cpu_frequency is not None else None
        ),
        attrs_fn=_cpu_freq_attrs,
    ),
    RpiHardwareSensorDescription(
        key="nvme_temperature",
        translation_key="nvme_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=1,
        available_fn=lambda m: m.nvme is not None and m.nvme.temperature_c is not None,
        value_fn=lambda m: m.nvme.temperature_c if m.nvme is not None else None,
        attrs_fn=_nvme_attrs,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    config_entry: RpiPowerNGConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up auto-discovered Raspberry Pi hardware diagnostic sensors."""
    runtime_data = config_entry.runtime_data
    coordinator = runtime_data.hardware_coordinator
    metrics = coordinator.data

    entities: list[SensorEntity] = [
        RaspberryPiHardwareSensor(
            config_entry,
            coordinator,
            description,
        )
        for description in HARDWARE_SENSOR_DESCRIPTIONS
        if description.available_fn(metrics)
    ]

    if runtime_data.board_info.psu_max_current_ma is not None:
        entities.append(
            RaspberryPiPsuMaxCurrentSensor(
                config_entry,
                runtime_data.board_info.psu_max_current_ma,
            )
        )

    if entities:
        async_add_entities(entities)


class RaspberryPiHardwareSensor(
    CoordinatorEntity[RpiHardwareCoordinator], SensorEntity
):
    """Diagnostic sensor backed by read-only Raspberry Pi Linux sysfs telemetry."""

    entity_description: RpiHardwareSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        config_entry: RpiPowerNGConfigEntry,
        coordinator: RpiHardwareCoordinator,
        description: RpiHardwareSensorDescription,
    ) -> None:
        """Initialize the hardware diagnostic sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{config_entry.entry_id}_{description.key}"
        self._attr_device_info = build_device_info(
            config_entry.entry_id,
            config_entry.runtime_data.board_info,
        )

    @property
    def available(self) -> bool:
        """Return True if coordinator succeeded and the sysfs metric is readable."""
        return (
            super().available
            and self.entity_description.value_fn(self.coordinator.data) is not None
        )

    @property
    def native_value(self) -> float | int | None:
        """Return the latest sensor value."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return optional extra sysfs attributes for this sensor."""
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data) or None


class RaspberryPiPsuMaxCurrentSensor(SensorEntity):
    """Diagnostic sensor reporting Pi 5 negotiated USB-PD PSU max current."""

    _attr_device_class = SensorDeviceClass.CURRENT
    _attr_native_unit_of_measurement = UnitOfElectricCurrent.MILLIAMPERE
    _attr_suggested_unit_of_measurement = UnitOfElectricCurrent.AMPERE
    _attr_suggested_display_precision = 1
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "psu_max_current"
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self,
        config_entry: RpiPowerNGConfigEntry,
        psu_max_current_ma: int,
    ) -> None:
        """Initialize the negotiated PSU max current sensor."""
        self._attr_unique_id = f"{config_entry.entry_id}_psu_max_current"
        self._attr_native_value = psu_max_current_ma
        self._attr_device_info = build_device_info(
            config_entry.entry_id,
            config_entry.runtime_data.board_info,
        )
