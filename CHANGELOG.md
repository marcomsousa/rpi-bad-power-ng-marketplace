# Changelog

All notable changes to **Raspberry Pi Power Supply Checker NG** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.0] - 2026-12-02

### Added
- **Rich Raspberry Pi `DeviceInfo`** powered by `rpi-bad-power-ng==0.3.0`: populates `model`, `hw_version` (PCB revision + hex code), `serial_number` (redacted in diagnostics), and `sw_version` (Linux kernel release) directly from `/proc/cpuinfo` and `platform.release()`.
- **Auto-discovered Raspberry Pi hardware & thermal diagnostic sensors (`sensor` platform)** via read-only Linux `hwmon` and `cpufreq` (zero `vcgencmd`, zero root required):
  - **CPU temperature** (`cpu_thermal` / `thermal_zone*`)
  - **RP1 temperature** (`rp1_adc` on Raspberry Pi 5)
  - **Cooling fan speed** (`pwmfan` RPM + `pwm`, `pwm_percent`, `cooling_state`, `cooling_max_state` attributes)
  - **CPU frequency** (`cpufreq/policy0` MHz + `min_mhz`, `max_mhz`, `governor` attributes)
  - **NVMe temperature** (`nvme` composite °C + `max_c`, `crit_c`, `alarm` attributes)
- Expanded **Diagnostics** export with redacted `board_info` (`serial_number` redacted) and live `hardware_metrics`.
- Updated translations across all 5 languages (`en`, `es`, `fr`, `de`, `pt`) and `icons.json`.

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
