"""Shared test fixtures for Raspberry Pi Power Supply Checker NG."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Self

import pytest
from rpi_bad_power_ng import BoardInfo, HardwareMetrics, RpiBadPowerError, UnderVoltage

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable
    from pathlib import Path
    from types import TracebackType


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(
    enable_custom_integrations: None,
) -> None:
    """Enable loading custom_components in all tests."""


@pytest.fixture(autouse=True)
def default_empty_board_and_hardware(monkeypatch: pytest.MonkeyPatch) -> None:
    """Isolate tests from the host machine's real /proc and /sys files."""
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.get_board_info",
        lambda: BoardInfo(),
    )
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.get_hardware_metrics",
        lambda: HardwareMetrics(),
    )
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.diagnostics.get_hardware_metrics",
        lambda: HardwareMetrics(),
    )


class FakeAsyncWatcher:
    """Fake async watcher yielding scripted events or exceptions."""

    def __init__(self, events: list[bool | BaseException]) -> None:
        self._events = list(events)
        self.closed = False

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.closed = True

    def __aiter__(self) -> AsyncIterator[bool]:
        return self

    async def __anext__(self) -> bool:
        if not self._events:
            raise StopAsyncIteration
        item = self._events.pop(0)
        await asyncio.sleep(0)
        if isinstance(item, BaseException):
            raise item
        return item


class FakeUnderVoltage(UnderVoltage):
    """Configurable UnderVoltage test double."""

    def __init__(
        self,
        *,
        values: list[bool | BaseException] | None = None,
        supports_push: bool = False,
        watch_streams: list[list[bool | BaseException]] | None = None,
        alarm_path: Path | None = None,
    ) -> None:
        self._values = list(values) if values is not None else [False]
        self._supports_push = supports_push
        self._watch_streams = list(watch_streams) if watch_streams is not None else []
        self._watchers: list[FakeAsyncWatcher] = []
        self.get_calls = 0
        self.emit_initial_args: list[bool] = []
        if alarm_path is not None:
            self.alarm_path = alarm_path

    @property
    def supports_push(self) -> bool:
        return self._supports_push

    def get(self) -> bool:
        self.get_calls += 1
        item = self._values.pop(0) if len(self._values) > 1 else self._values[0]
        if isinstance(item, BaseException):
            raise item
        return item

    def async_watch(self, *, emit_initial: bool = True) -> FakeAsyncWatcher:  # type: ignore[override]
        self.emit_initial_args.append(emit_initial)
        events = self._watch_streams.pop(0) if self._watch_streams else []
        watcher = FakeAsyncWatcher(events)
        self._watchers.append(watcher)
        return watcher


class BlockingAsyncWatcher:
    """Watcher that blocks until cancelled (to verify clean unload cancellation)."""

    def __init__(self) -> None:
        self.entered = asyncio.Event()
        self.cancelled = False
        self.closed = False

    async def __aenter__(self) -> Self:
        self.entered.set()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.closed = True

    def __aiter__(self) -> AsyncIterator[bool]:
        return self

    async def __anext__(self) -> bool:
        try:
            await asyncio.Future()
        except asyncio.CancelledError:
            self.cancelled = True
            raise
        raise StopAsyncIteration


def make_error(msg: str = "sysfs read error") -> RpiBadPowerError:
    """Build a test RpiBadPowerError."""
    return RpiBadPowerError(msg)


def patch_new_under_voltage(
    monkeypatch: pytest.MonkeyPatch,
    factory: Callable[[], UnderVoltage | None],
) -> None:
    """Patch new_under_voltage in both __init__ and config_flow modules."""
    monkeypatch.setattr("custom_components.rpi_power_ng.new_under_voltage", factory)
    monkeypatch.setattr(
        "custom_components.rpi_power_ng.config_flow.new_under_voltage", factory
    )
