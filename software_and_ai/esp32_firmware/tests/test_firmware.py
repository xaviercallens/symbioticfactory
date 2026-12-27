"""
Symbiotic Factory — firmware tests
==================================
License: GNU GPLv3

Two things happen here:

1. `test_control_logic_suite` compiles `test/test_control_logic.c` against
   `src/control_logic.h` with the host C compiler and runs it. That is where
   the real assertions live (~2,500 of them); this is the wrapper that makes
   them runnable with one command and visible to CI.

2. The remaining tests read the firmware sources and fail if a fixed defect
   comes back — PWM on the relay, the halved LED period, the invented pH
   mapping, or a heater with nothing between it and the PID.

Run: pytest software_and_ai/esp32_firmware/tests -q

Neither of these touches hardware. Nothing in this firmware has been run on an
ESP32.
"""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

FIRMWARE_DIR = Path(__file__).resolve().parents[1]
SRC = FIRMWARE_DIR / "src"


def _source(name):
    return (SRC / name).read_text()


def _code(name):
    """The source with comments stripped.

    The fixes are documented in place by quoting the defective code, so a
    naive substring search would find the old `analogWrite` and the old pH
    mapping in the comments that explain why they are gone. The guards below
    look at code only.
    """
    text = _source(name)
    out = []
    i = 0
    while i < len(text):
        if text.startswith("//", i):
            j = text.find("\n", i)
            i = len(text) if j < 0 else j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = len(text) if j < 0 else j + 2
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def _c_compiler():
    for candidate in ("cc", "gcc", "clang"):
        path = shutil.which(candidate)
        if path:
            return path
    return None


def test_control_logic_suite():
    """Compile and run test/test_control_logic.c on this machine."""
    cc = _c_compiler()
    if cc is None:
        pytest.skip("no C compiler found (cc, gcc or clang)")

    with tempfile.TemporaryDirectory() as tmp:
        binary = os.path.join(tmp, "test_control_logic")
        build = subprocess.run(
            [cc, "-std=c99", "-Wall", "-Wextra", "-Werror",
             "-I", str(SRC),
             str(FIRMWARE_DIR / "test" / "test_control_logic.c"),
             "-lm", "-o", binary],
            capture_output=True, text=True,
        )
        assert build.returncode == 0, f"build failed:\n{build.stderr}"
        assert build.stderr == "", f"warnings are errors here:\n{build.stderr}"

        run = subprocess.run([binary], capture_output=True, text=True)
        assert run.returncode == 0, run.stdout + run.stderr
        assert "0 failures" in run.stdout, run.stdout


# ---------------------------------------------------------------------------
# Regression guards on the sources
# ---------------------------------------------------------------------------
def test_no_pwm_on_the_heater_relay():
    """A mechanical relay cannot follow ~1 kHz PWM; it chatters and welds."""
    src = _code("fire_pid_controller.h")
    heater_lines = [line for line in src.splitlines()
                    if "HEATER_RELAY_PIN" in line]
    assert heater_lines, "the heater pin vanished"
    for line in heater_lines:
        assert "analogWrite" not in line, \
            f"PWM is back on the relay: {line.strip()}"
    assert "ledcWrite" not in src, "LEDC PWM on a relay is the same mistake"
    assert "sf_relay_update" in src, "the relay is no longer time-proportioned"


def test_no_pwm_on_the_dosing_pumps():
    """Dose length meters the reagent; PWM-ing the pump does not."""
    src = _code("fire_pid_controller.h")
    for pin in ("ACID_PUMP_PIN", "BASE_PUMP_PIN"):
        for line in src.splitlines():
            if pin in line:
                assert "analogWrite" not in line, \
                    f"PWM is back on a dosing pump: {line.strip()}"


def test_pumps_are_gated_on_calibration():
    src = _code("fire_pid_controller.h")
    assert "phIsCalibrated()" in src
    # The guard must come before any pump is driven high.
    guard = src.index("if (!phIsCalibrated())")
    dose = src.index("digitalWrite(BASE_PUMP_PIN, baseOn")
    assert guard < dose, "the pumps are actuated before the calibration check"


def test_the_invented_ph_mapping_is_gone():
    src = _code("fire_pid_controller.h")
    assert "map(sensorValue" not in src
    assert "0, 4095, 0, 140" not in src, \
        "the fabricated 0-4095 -> pH 0-14 line is back"
    assert "sf_ph_from_counts" in src


def test_led_half_period_is_in_microseconds():
    src = _code("water_led_pulsing.h")
    assert "1000.0 / currentPulseFrequencyHz" not in src, \
        "the halved pulse period is back"
    assert "sf_led_half_period_us" in src
    assert "micros()" in src


def test_led_frequency_requests_are_validated():
    src = _code("water_led_pulsing.h")
    assert "sf_led_frequency_is_valid" in src


def test_interlock_runs_before_the_controller():
    """The cutoff must not depend on the PID having behaved."""
    src = _code("fire_pid_controller.h")
    interlock = src.index("sf_interlock_update(&thermalInterlock")
    compute = src.index("tempPID.Compute()", interlock - 2000)
    assert interlock < compute, "the PID runs before the interlock is checked"
    assert "sf_relay_force_off" in src, "there is no path that forces the relay off"
    # ...and the veto must reach the pin, not merely the PID's input.
    assert "digitalWrite(HEATER_RELAY_PIN, heaterOn ? HIGH : LOW)" in src


def test_interlock_latches_and_needs_an_explicit_reset():
    logic = _code("control_logic.h")
    assert "sf_interlock_reset" in logic
    main = _code("main.cpp")
    assert 'message == "CONFIRM"' in main, \
        "a latched over-temperature trip can be cleared without confirmation"


def test_mqtt_setpoints_are_range_checked():
    """An MQTT broker is not a trusted source of a heater setpoint."""
    main = _code("main.cpp")
    assert "updateTempSetpoint" in main
    fire = _code("fire_pid_controller.h")
    assert "sf_temp_setpoint_is_valid" in fire
    assert "sf_ph_setpoint_is_valid" in fire


def test_uncalibrated_ph_is_published_as_null_not_as_a_number():
    main = _code("main.cpp")
    assert '\\"ph\\":null' in main, \
        "an uncalibrated probe must not publish a fabricated pH"


def test_no_claim_of_hardware_validation():
    """Required by the brief: do not claim the firmware is tested on hardware."""
    for name in ("main.cpp", "fire_pid_controller.h"):
        src = _source(name).upper()
        assert "NOT TESTED ON HARDWARE" in src or \
               "NOT VALIDATED ON HARDWARE" in src, \
            f"{name} does not say it is untested on hardware"
    readme = (FIRMWARE_DIR / "README.md").read_text().lower()
    for claim in ("hardware validated", "tested on hardware",
                  "hardware-in-the-loop", "field tested"):
        assert claim not in readme, f"README claims '{claim}'"


def test_thermal_cutout_is_recommended():
    """Software is not a safety device, and the firmware must say so."""
    src = _source("fire_pid_controller.h").lower()  # comments count here
    assert "thermal" in src and ("cutout" in src or "fuse" in src), \
        "the firmware does not tell the builder to fit a thermal cutout"
