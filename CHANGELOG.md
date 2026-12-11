# Changelog

All notable changes to **Raspberry Pi Power Supply Checker NG** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.3.0] - 2026-12-11

### Added
- **Isolated `rpi_bad_power_ng` namespace** (`rpi-bad-power-ng==0.4.0`): eliminates legacy `rpi-bad-power==0.1.0` module shadowing when co-installed alongside Home Assistant Core's built-in `rpi_power`.
- **New diagnostic entities**:
  - **Cooling fan duty cycle** (`%`) — exposes PWM duty cycle as a numeric `MEASUREMENT` sensor (works for both active coolers and tachometer-less PoE / PoE+ HAT fans).
  - **NVMe thermal alarm** (`BinarySensorDeviceClass.HEAT`) — exposes `nvme.alarm` directly.
  - **Power supply max current** (`SensorDeviceClass.CURRENT`) — exposes Raspberry Pi 5 negotiated USB-PD current limit (`psu_max_current_ma`, e.g., `5.0 A` vs `3.0 A`).
- **Enriched `DeviceInfo.model_id`** populated from decoded Raspberry Pi SoC processor (`board_info.processor`, e.g., `BCM2712`), plus state-based icons (`mdi:flash-alert` / `mdi:thermometer-alert`) in `icons.json`.
- **Marketplace `zip_release` packaging** (`hacs.json` + `.github/workflows/release.yml` publishing `rpi_power_ng.zip`).

### Fixed
- **Push-mode reliability & race fixes**:
  - Guarded `RaspberryPiPowerBinarySensor.async_update()` against concurrent `homeassistant.update_entity` calls while the push watcher task is active.
  - Switched `_async_watch_loop()` to `emit_initial=True` with exponential backoff (`5s`–`60s`) so voltage transitions during startup/reconnect are never missed.
- **Single-read coordinators & diagnostics**:
  - Added `RpiThrottledCoordinator` so the 3 legacy `get_throttled` binary sensors share one sysfs read per 30 s, and set `always_update=False` on coordinators.
  - Enforced a single `get_throttled` read inside `diagnostics.py` for `UnderVoltageLegacy`.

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
