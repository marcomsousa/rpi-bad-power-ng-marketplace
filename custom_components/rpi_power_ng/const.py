"""Constants for Raspberry Pi Power Supply Checker NG."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "rpi_power_ng"
NAME: Final = "Raspberry Pi Power Supply Checker NG"
ISSUE_UNDER_VOLTAGE: Final = "under_voltage_detected"

DESCRIPTION_NORMALIZED: Final = "Voltage normalized. Everything is working as intended."
DESCRIPTION_UNDER_VOLTAGE: Final = (
    "Under-voltage was detected. Consider getting an uninterruptible power supply"
    " for your Raspberry Pi."
)

WATCHER_RETRY_MIN_DELAY: Final[float] = 5.0
WATCHER_RETRY_MAX_DELAY: Final[float] = 60.0
