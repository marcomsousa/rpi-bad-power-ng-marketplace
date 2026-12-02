# Changelog

All notable changes to **Raspberry Pi Power Supply Checker NG** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-02

### Added
- Initial Home Assistant Marketplace / HACS custom integration (`rpi_power_ng`) powered by [`rpi-bad-power-ng==0.2.0`](https://pypi.org/project/rpi-bad-power-ng/).
- Real-time kernel `sysfs_notify` push monitoring (`local_push`) via `UnderVoltageNew.async_watch()`, catching transient voltage sags immediately with zero polling overhead and automatic fallback to polling on legacy Linux 4.14–4.18 kernels.
- Clean `available` state handling and automatic reconnect on transient sysfs I/O errors (`OSError` / `RpiBadPowerError`).
- Fixable persistent Home Assistant Repair issue raised whenever under-voltage is detected.
- Optional `get_throttled` diagnostic binary sensors (`ARM frequency capped`, `Throttled`, `Soft temperature limit`) with `occurred_since_boot` attributes on kernels exposing the legacy firmware bitmask.
- Config entry diagnostics export (`diagnostics.py`).
- English, Spanish, French, German, and Portuguese translations (`en.json`, `es.json`, `fr.json`, `de.json`, `pt.json`) and local Home Assistant 2026.3+ brand icons (`brand/icon.png`, `brand/icon@2x.png`).
- HACS Action, Hassfest, Ruff, Mypy, and Pytest CI workflows.
