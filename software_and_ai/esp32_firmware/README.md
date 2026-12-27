# ⚙️ Symbiotic Factory — ESP32 Edge Firmware

Real-time control for MODULE II (WATER, flashing-light cycloreactor) and
MODULE IV (FIRE, *Clostridium* fermentation), with MQTT telemetry to the Edge
AI node.

> ## ⚠️ This firmware has never been run on hardware
>
> Not on an ESP32, not on a relay, not on a probe, not on a pump, not on a
> fermenter. The only verification that exists is a host-compiled unit-test
> suite over the control logic (`test/test_control_logic.c`, ~2,500 assertions).
> Compilation for the ESP32 target has not been checked either, because
> PlatformIO and the Arduino-ESP32 core are not installed here.
>
> Treat every number below as a design intent, not as a measurement.

## Safety before anything else

**Fit a thermal cutout.** The over-temperature interlock in
`src/fire_pid_controller.h` is firmware: a microcontroller that hangs, browns
out, or is being reflashed stops enforcing it and leaves the relay in whatever
state it was in. A bimetallic thermostat or thermal fuse, wired in series with
the heater and opening below the vessel's rating, is the protection. The
interlock is a convenience on top of it.

The heater relay is also switched, with a dwell — see below — so it is not
capable of the high-frequency chatter that welds contacts closed. That is a
reliability fix, not a safety one.

## What this revision fixed

| # | Defect | Effect | Fix |
|---|---|---|---|
| 1 | Pulse interval computed as a full period, used as a half period | The strip ran at **half** the requested frequency — the documented 25 Hz setpoint delivered 12.5 Hz — and the millisecond integer truncated the rest (30 Hz → 33 ms → 30.3 Hz) | Half period in **microseconds**, `sf_led_half_period_us()` |
| 2 | `analogWrite(HEATER_RELAY_PIN, …)` — ~1 kHz PWM into a mechanical relay | The armature takes 5–10 ms to move, so it does not switch: it buzzes, arcs, and leaves the heater in an undefined state. Relays fail welded closed this way | **Time-proportioned** switching: a 2 s window, 200 ms minimum dwell, `digitalWrite` |
| 3 | pH read as `map(analogRead(pin), 0, 4095, 0, 140) / 10.0` | An invented straight line asserting 0 counts = pH 0 and full scale = pH 14. No glass electrode behaves that way; the error is whole pH units, and acid and base were dosed from it | **Two-point calibration** (pH 4.01 / 6.86) stored in NVS; **pumps refuse to run until it is done and plausible** |
| 4 | Nothing between the heater and the PID's own output | A probe that fell out returned −127 °C, the `currentTemp > -100` guard skipped `Compute()`, and the last duty stayed on the relay indefinitely | **Latching over-temperature cutoff** at 45 °C, independent of the PID, plus sensor-fault and staleness detection; manual reset only |
| 5 | Pumps driven continuously from the controller | pH takes tens of seconds to reach the probe, so the loop overshoots whatever its gains are | Fixed 500 ms doses separated by a 30 s mixing dwell |
| 6 | MQTT setpoints accepted unchecked | `symbiotic/fire/set_ph` would have taken any value; nothing bounded the temperature at all | Every setpoint range-checked; rejections logged |
| 7 | pH published even when meaningless | The Edge AI could train on a fabricated reading | Telemetry publishes `"ph": null` with `"ph_calibrated": false` |

## Layout

```
esp32_firmware/
├── platformio.ini
├── src/
│   ├── control_logic.h          # the decisions, with no hardware attached
│   ├── fire_pid_controller.h    # MODULE IV: temperature + pH, interlock, dosing
│   ├── water_led_pulsing.h      # MODULE II: flashing-light pulse timing
│   └── main.cpp                 # Wi-Fi, MQTT, serial console, telemetry
├── test/
│   └── test_control_logic.c     # host-compiled unit tests (no Arduino core)
└── tests/
    └── test_firmware.py         # pytest wrapper + source regression guards
```

`control_logic.h` is deliberately free of `<Arduino.h>`: timestamps and sensor
readings come in as arguments, decisions come out as return values, and the
file compiles as both C99 and C++. That is what makes the logic testable off
the target — every defect above was a logic defect.

## Running the tests

```bash
cc -std=c99 -Wall -Wextra -Werror -Isrc test/test_control_logic.c -lm -o /tmp/sf_test && /tmp/sf_test
```

or, from the repository root:

```bash
python -m pytest software_and_ai/esp32_firmware/tests -q
```

The pytest file compiles and runs the C suite, then re-reads the firmware
sources and fails if any of the seven defects above reappears.

## Commissioning the pH probe

The pumps stay disabled until this is done. Over the serial console at 115200
baud:

1. Rinse the probe in distilled water, blot it dry, stand it in **pH 4.01**
   buffer, wait for the reading to settle, then send `CAL LOW`.
2. Rinse and blot again, stand it in **pH 6.86** (or 7.00) buffer, wait, then
   send `CAL HIGH`.
3. The firmware computes counts-per-pH and accepts the calibration only if it
   falls between 40 and 600 counts per pH unit. Outside that range, something
   is wrong with the probe, the signal board's gain or the buffers, and dosing
   stays disabled.

`CAL CLEAR` forgets the calibration. `STATUS` prints the control state.
`RESET` clears a latched thermal interlock — do not send it without finding
out why the interlock tripped.

Recalibrate on the schedule the probe's datasheet gives; a glass electrode
drifts, and nothing here detects drift.

## MQTT interface

| Topic | Direction | Payload | Bounds |
|---|---|---|---|
| `symbiotic/water/set_hz` | in | float Hz | 0.5–100 |
| `symbiotic/fire/set_ph` | in | float pH | 4.0–8.0 |
| `symbiotic/fire/set_temp` | in | float °C | 15.0–43.0 |
| `symbiotic/fire/reset_interlock` | in | `CONFIRM` | exact match required |
| `symbiotic/telemetry/state` | out | JSON: `temp`, `ph`, `hz`, `duty`, `interlock`, `ph_calibrated` | every 5 s |

Out-of-range commands are rejected and logged, not clamped. Note that the
broker is unauthenticated and unencrypted; anything that can reach it can send
a setpoint. The range checks bound the damage, they do not prevent it.

## Known limitations

* **Never run on hardware**, including never compiled for the target here.
* The **PID gains are inherited, not tuned** (`Kp_t = 2.0, Ki_t = 0.5,
  Kd_t = 0.1`). They have not been run against a real vessel. Expect to tune
  them, and expect the interlock to earn its keep while you do.
* Writing 60 WS2812B pixels takes **1.8 ms with interrupts disabled**, which is
  why 100 Hz is the ceiling: above it the write is a large fraction of the half
  period. It also stalls the FIRE loop for that long — acceptable for a thermal
  process, not for anything faster.
* The ESP32 ADC is **markedly non-linear near both rails**. Two-point
  calibration corrects the scale and offset, not the curvature; keep the
  working range away from 0 and 4095 counts.
* **No watchdog** is configured. A hung loop leaves the relay where it is.
* **No stirring, level, pressure or gas-flow sensing**, and no interlock on
  any of them.
* Wi-Fi credentials are **placeholders in `main.cpp`**; move real ones to an
  untracked header or NVS before flashing.
