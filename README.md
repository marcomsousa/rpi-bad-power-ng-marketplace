# Raspberry Pi Power Supply Checker NG

[![Validate](https://github.com/marcomsousa/rpi-bad-power-ng-marketplace/actions/workflows/validate.yml/badge.svg)](https://github.com/marcomsousa/rpi-bad-power-ng-marketplace/actions/workflows/validate.yml)
[![CI](https://github.com/marcomsousa/rpi-bad-power-ng-marketplace/actions/workflows/ci.yml/badge.svg)](https://github.com/marcomsousa/rpi-bad-power-ng-marketplace/actions/workflows/ci.yml)
[![Release Asset](https://github.com/marcomsousa/rpi-bad-power-ng-marketplace/actions/workflows/release.yml/badge.svg)](https://github.com/marcomsousa/rpi-bad-power-ng-marketplace/actions/workflows/release.yml)
[![GitHub Release](https://img.shields.io/github/v/release/marcomsousa/rpi-bad-power-ng-marketplace?logo=github)](https://github.com/marcomsousa/rpi-bad-power-ng-marketplace/releases)
[![GitHub Downloads](https://img.shields.io/github/downloads/marcomsousa/rpi-bad-power-ng-marketplace/total?logo=github)](https://github.com/marcomsousa/rpi-bad-power-ng-marketplace/releases)
[![Active Installs](https://img.shields.io/badge/dynamic/json?color=41BDF5&logo=home-assistant&logoColor=white&label=Active%20installs&query=%24.rpi_power_ng.total&url=https%3A%2F%2Fanalytics.home-assistant.io%2Fcustom_integrations.json)](https://analytics.home-assistant.io/custom_integrations.json)
[![HACS Default](https://img.shields.io/badge/HACS-Default-41BDF5.svg?logo=homeassistantcommunitystore&logoColor=white)](https://github.com/hacs/default)
[![Home Assistant 2026.3+](https://img.shields.io/badge/Home%20Assistant-2026.3%2B-41BDF5?logo=home-assistant&logoColor=white)](hacs.json)
[![IoT Class: Local Push](https://img.shields.io/badge/IoT%20Class-Local%20Push-41BDF5?logo=home-assistant&logoColor=white)](custom_components/rpi_power_ng/manifest.json)
[![Raspberry Pi](https://img.shields.io/badge/Raspberry%20Pi-3%20%7C%204%20%7C%205%20%7C%20Zero%202%20W-A22846?logo=raspberrypi&logoColor=white)](#compatibility)
[![rpi-bad-power-ng](https://img.shields.io/pypi/v/rpi-bad-power-ng?label=rpi-bad-power-ng&logo=pypi&logoColor=white)](https://pypi.org/project/rpi-bad-power-ng/)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Checked with mypy](https://www.mypy-lang.org/static/mypy_badge.svg)](https://mypy-lang.org/)
[![Last Commit](https://img.shields.io/github/last-commit/marcomsousa/rpi-bad-power-ng-marketplace)](https://github.com/marcomsousa/rpi-bad-power-ng-marketplace/commits/main)
[![License: MIT](https://img.shields.io/github/license/marcomsousa/rpi-bad-power-ng-marketplace)](LICENSE)
[![FOSSA Status](https://app.fossa.com/api/projects/git%2Bgithub.com%2Fmarcomsousa%2Frpi-bad-power-ng-marketplace.svg?type=shield)](https://app.fossa.com/projects/git%2Bgithub.com%2Fmarcomsousa%2Frpi-bad-power-ng-marketplace?ref=badge_shield)

Next-generation **Home Assistant Marketplace / HACS** custom integration (`rpi_power_ng`) for real-time Raspberry Pi under-voltage and power-supply health monitoring, powered by [`rpi-bad-power-ng`](https://github.com/marcomsousa/rpi-bad-power-ng).

## Why NG?

Home Assistant Core's built-in `rpi_power` integration still relies on `rpi-bad-power==0.1.0` (released in 2020) and polls every 30 seconds—missing brief under-voltage sags and crashing on transient sysfs read errors.

**Raspberry Pi Power Supply Checker NG** upgrades the experience end to end:

- **Real-time kernel push (`local_push`)** — Uses Linux `sysfs_notify` (`POLLPRI | POLLERR`) on `in0_lcrit_alarm` (Linux 4.19+ through Raspberry Pi 5) to detect transient voltage sags immediately with zero polling overhead, falling back automatically to polling on Linux 4.14–4.18 kernels.
- **Resilient error recovery** — Handles transient sysfs I/O and permission errors gracefully by marking entities unavailable and automatically resuming when the sysfs file recovers.
- **Actionable Repair issues** — Creates a persistent, fixable Home Assistant Repair issue whenever under-voltage is detected (and avoids spurious "Voltage normalized" logs on boot).
- **Rich Raspberry Pi device identity** — Automatically populates `model`, `model_id` (SoC processor), hardware revision, serial number (redacted in diagnostics), and Linux kernel version on the Home Assistant device page.
- **Auto-discovered hardware & thermal diagnostic sensors** — Exposes CPU temperature (with trip points), Raspberry Pi 5 RP1 temperature, active cooler / PoE HAT fan speed (`RPM`) and PWM duty cycle (`%`), CPU frequency (`MHz` + governor), NVMe SSD temperature/alarm (with model, firmware, and PCIe link speed/width), RTC backup battery voltage (when fitted), and Raspberry Pi 5 negotiated USB-PD PSU max current (`A`, official PSU flag, and PDO profiles).
- **Raspberry Pi 5 PMIC power & voltage telemetry (`/dev/vcio`)** — Exposes `5V input voltage` (`EXT5V_V`), `Total PMIC power` (`W`), `SoC core voltage` (`V`), and `SoC core current` (`A`) via pure-Python VideoCore mailbox `ioctl` (no `vcgencmd` binary; toggleable in **Options**).
- **Extended `get_throttled` diagnostic sensors** — Automatically exposes `ARM frequency capped`, `Throttled`, and `Soft temperature limit` binary sensors (with `occurred_since_boot` attributes) via a single shared coordinator from legacy sysfs or `/dev/vcio` on Raspberry Pi 5 / Linux 6.x kernels.
- **Under-voltage incident tracking & Options flow** — Tracks `under_voltage_events` and `last_under_voltage` timestamp on `Power status` and lets you configure the hardware/PMIC polling interval (`10–300 s`) and PMIC polling directly in **Configure**.
- **Built-in Diagnostics** — Download sanitized reader, sysfs path, options, push capability, throttling telemetry, `board_info` (incl. USB-PD/bootloader), and `hardware_metrics` (incl. PMIC) directly from the device page.
- **Zero external system tools** — Pure read-only Linux sysfs access; works natively on Home Assistant OS and Docker containers without `vcgencmd` or root privileges.

## Compatibility

- **Home Assistant:** `2026.3.0` or newer (including Home Assistant 2026.11+ built-in **Marketplace**).
- **Hardware / Kernel:** Raspberry Pi running Linux kernel **4.14+** (Raspberry Pi 3, 4, 5, Zero 2 W, CM4/CM5):
  - **Linux 4.19+ (recommended, including Raspberry Pi 5):** Real-time `local_push` via `/sys/class/hwmon/hwmon*/in0_lcrit_alarm` (`raspberrypi-hwmon`).
  - **Linux 4.14–4.18 (legacy):** Polling via `/sys/devices/platform/soc/soc:firmware/get_throttled` plus extended throttling sensors.

## Installation

### Home Assistant Marketplace (2026.11+) / HACS (Recommended)

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=marcomsousa&repository=rpi-bad-power-ng-marketplace&category=integration)

1. Open **Settings → Marketplace** (or **HACS** on Home Assistant < 2026.11).
2. Search for **Raspberry Pi Power Supply Checker NG** and select it.
3. Click **Download**.
4. **Restart Home Assistant**.
5. Go to **Settings → Devices & services → Add integration**, search for **Raspberry Pi Power Supply Checker NG**, and confirm setup.

### Manual Installation

1. Copy `custom_components/rpi_power_ng` into your Home Assistant `config/custom_components/` directory.
2. Restart Home Assistant.
3. Add **Raspberry Pi Power Supply Checker NG** via **Settings → Devices & services**.

## Entities Provided

| Entity | Device Class | Category | Description |
|---|---|---|---|
| **Power status** | `problem` | Diagnostic | `Problem` (`on`) when under-voltage is detected; `OK` (`off`) when voltage is normal. Exposes `monitoring_mode`, `under_voltage_events`, and `last_under_voltage`. |
| **CPU temperature** | `temperature` | Diagnostic | SoC / CPU temperature (`°C`) from `cpu_thermal` / `thermal_zone*` plus active/critical trip point attributes. |
| **RP1 temperature** *(Raspberry Pi 5)* | `temperature` | Diagnostic | RP1 I/O controller die temperature (`°C`) from `rp1_adc`. |
| **Cooling fan speed** *(PWM fan)* | — (`RPM`) | Diagnostic | Active cooler speed (`RPM`) plus `pwm`, `pwm_percent`, and `cooling_state` attributes. |
| **Cooling fan duty cycle** *(PWM / PoE HAT fan)* | — (`%`) | Diagnostic | Fan PWM duty cycle (`%`) plus `pwm`, `cooling_state`, and `cooling_max_state` attributes. |
| **CPU frequency** | `frequency` | Diagnostic | Current CPU scaling frequency (`MHz`) plus `min_mhz`, `max_mhz`, and `governor` attributes. |
| **NVMe temperature** *(NVMe SSD)* | `temperature` | Diagnostic | NVMe composite temperature (`°C`) plus `max_c`, `crit_c`, `alarm`, `model`, `firmware_rev`, PCIe link speed/width, and secondary sensor temps. |
| **NVMe thermal alarm** *(NVMe SSD)* | `heat` | Diagnostic | `On` (`Problem`) when the NVMe controller asserts `temp1_alarm`. |
| **Power supply max current** *(Raspberry Pi 5)* | `current` | Diagnostic | Negotiated USB-PD / bootloader max supply current (e.g., `5.0 A` vs `3.0 A`) plus `official_rpi_psu`, `usb_max_current_enabled`, over-current flags, and `usb_pd_profiles`. |
| **5V input voltage** *(Raspberry Pi 5 `/dev/vcio`)* | `voltage` | Diagnostic | Live PMIC `EXT5V_V` input voltage (`V`) — early visibility into sag before the `4.63 V` alarm. |
| **Total PMIC power** *(Raspberry Pi 5 `/dev/vcio`)* | `power` | Diagnostic | Summed power (`W`) across all paired PMIC voltage × current rails. |
| **SoC core voltage** *(Raspberry Pi 5 `/dev/vcio`)* | `voltage` | Diagnostic | Live PMIC `VDD_CORE_V` rail voltage (`V`). |
| **SoC core current** *(Raspberry Pi 5 `/dev/vcio`)* | `current` | Diagnostic | Live PMIC `VDD_CORE_A` rail current (`A`). |
| **RTC battery voltage** *(Raspberry Pi 5, when fitted)* | `voltage` | Diagnostic | Backup battery voltage (`V`) from `/sys/class/rtc/rtc0/battery_voltage` plus charging thresholds. |
| **ARM frequency capped** *(sysfs or `/dev/vcio`)* | `problem` | Diagnostic | Active ARM frequency capping flag + `occurred_since_boot` attribute. |
| **Throttled** *(sysfs or `/dev/vcio`)* | `problem` | Diagnostic | Active firmware throttling flag + `occurred_since_boot` attribute. |
| **Soft temperature limit** *(sysfs or `/dev/vcio`)* | `problem` | Diagnostic | Active soft temperature limit flag + `occurred_since_boot` attribute. |

## Development

```bash
uv sync --all-groups
uv run ruff check .
uv run ruff format --check .
uv run mypy custom_components tests
uv run pytest
```

## Credits

- Powered by [`marcomsousa/rpi-bad-power-ng`](https://github.com/marcomsousa/rpi-bad-power-ng), an independent continuation of [`shenxn/rpi-bad-power`](https://github.com/shenxn/rpi-bad-power).
- Inspired by Home Assistant Core's built-in `rpi_power` integration by [@shenxn](https://github.com/shenxn) and [@swetoast](https://github.com/swetoast).
- Maintained by [@marcomsousa](https://github.com/marcomsousa) under the MIT License.


## License
[![FOSSA Status](https://app.fossa.com/api/projects/git%2Bgithub.com%2Fmarcomsousa%2Frpi-bad-power-ng-marketplace.svg?type=large)](https://app.fossa.com/projects/git%2Bgithub.com%2Fmarcomsousa%2Frpi-bad-power-ng-marketplace?ref=badge_large)