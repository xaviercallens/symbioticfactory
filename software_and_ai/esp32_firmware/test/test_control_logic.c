/*
 * test_control_logic.c — host-compiled tests for the firmware's decisions.
 * License: GNU GPLv3
 *
 * No hardware, no Arduino core, no PlatformIO: just the header under test.
 *
 *     cc -std=c99 -Wall -Wextra -Isrc test/test_control_logic.c -lm -o /tmp/t && /tmp/t
 *
 * or `python -m pytest tests` from this directory, which does the same.
 */

#include <math.h>
#include <stdio.h>
#include <string.h>

#include "control_logic.h"

static int failures = 0;
static int checks = 0;

#define CHECK(cond, ...)                                                       \
    do {                                                                       \
        checks++;                                                              \
        if (!(cond)) {                                                         \
            failures++;                                                        \
            printf("  FAIL %s:%d: ", __FILE__, __LINE__);                      \
            printf(__VA_ARGS__);                                               \
            printf("\n");                                                      \
        }                                                                      \
    } while (0)

#define CLOSE(a, b, tol) (fabs((double)(a) - (double)(b)) <= (tol))

/* -------------------------------------------------------------------- */
static void test_led_frequency_is_not_halved(void)
{
    /* The regression: the old firmware used `1000 / f` ms as the time between
     * toggles, so a 25 Hz setpoint delivered 12.5 Hz. */
    const float requested[] = {1.0f, 5.0f, 25.0f, 30.0f, 50.0f, 70.0f, 100.0f};
    size_t i;

    printf("LED pulse timing\n");
    for (i = 0; i < sizeof(requested) / sizeof(requested[0]); i++) {
        float f = requested[i];
        uint32_t half = sf_led_half_period_us(f);
        float got = sf_led_actual_hz(half);
        CHECK(CLOSE(got, f, 0.02 * f), "%.1f Hz requested, %.3f Hz delivered",
              (double)f, (double)got);
    }

    /* The old arithmetic, reproduced, so the test documents what it fixed. */
    {
        unsigned long old_interval_ms = (unsigned long)(1000.0 / 25.0);
        double old_hz = 1000.0 / (2.0 * (double)old_interval_ms);
        CHECK(CLOSE(old_hz, 12.5, 1e-9),
              "the old 25 Hz setpoint should work out at 12.5 Hz, got %.3f",
              old_hz);
    }

    /* Millisecond truncation: 30 Hz wants a 16.667 ms half period. */
    CHECK(sf_led_half_period_us(30.0f) == 16667u,
          "30 Hz half period is %u us", sf_led_half_period_us(30.0f));
    {
        unsigned long truncated = (unsigned long)(1000.0 / 30.0); /* 33 */
        double truncated_hz = 1000.0 / (double)truncated;
        CHECK(!CLOSE(truncated_hz, 30.0, 0.1),
              "truncation should be visible at 30 Hz, got %.3f", truncated_hz);
    }

    CHECK(!sf_led_frequency_is_valid(0.0f), "0 Hz must be rejected");
    CHECK(!sf_led_frequency_is_valid(-5.0f), "negative Hz must be rejected");
    CHECK(!sf_led_frequency_is_valid(1000.0f), "1 kHz must be rejected");
    CHECK(sf_led_frequency_is_valid(25.0f), "25 Hz must be accepted");

    /* 60 pixels take 1.8 ms to write; at 100 Hz that is 36% of the half
     * period, which is why 100 Hz is the ceiling. */
    CHECK(SF_LED_STRIP_WRITE_US(60) == 1800u, "60 pixels take %u us",
          SF_LED_STRIP_WRITE_US(60));
    CHECK(SF_LED_STRIP_WRITE_US(60) < sf_led_half_period_us(SF_LED_MAX_HZ),
          "the strip write must fit inside the half period at max frequency");
}

/* -------------------------------------------------------------------- */
static void test_ph_requires_two_point_calibration(void)
{
    sf_ph_calibration_t cal;

    printf("pH calibration\n");

    sf_ph_calibration_clear(&cal);
    CHECK(!sf_ph_calibration_is_valid(&cal),
          "a cleared calibration must not be valid");
    CHECK(sf_ph_from_counts(&cal, 2000) < 0.0f,
          "an uncalibrated probe must not return a pH");

    /* One buffer is not enough. */
    cal.counts_low = 2600;
    cal.have_low = true;
    CHECK(!sf_ph_calibration_is_valid(&cal),
          "one buffer must not be enough");

    /* Two buffers, a realistic inverting board: pH 4.01 -> 2600 counts,
     * pH 6.86 -> 2100 counts, i.e. -175 counts per pH unit. */
    cal.counts_high = 2100;
    cal.have_high = true;
    CHECK(sf_ph_calibration_is_valid(&cal), "two buffers should calibrate");
    CHECK(CLOSE(sf_ph_counts_per_unit(&cal), -175.44, 0.01),
          "slope is %.2f counts/pH", (double)sf_ph_counts_per_unit(&cal));

    /* The buffers themselves must read back. */
    CHECK(CLOSE(sf_ph_from_counts(&cal, 2600), 4.01, 0.01),
          "low buffer reads %.3f", (double)sf_ph_from_counts(&cal, 2600));
    CHECK(CLOSE(sf_ph_from_counts(&cal, 2100), 6.86, 0.01),
          "high buffer reads %.3f", (double)sf_ph_from_counts(&cal, 2100));
    /* And so must a point between them. */
    CHECK(CLOSE(sf_ph_from_counts(&cal, 2350), 5.435, 0.01),
          "midpoint reads %.3f", (double)sf_ph_from_counts(&cal, 2350));

    /* The defect: the old map(counts, 0, 4095, 0, 140)/10 line. At 2350
     * counts it claims pH 8.03 where the calibrated probe says 5.44 — the
     * difference between an ethanol-selective fermentation and a dead one. */
    {
        double old_ph = (2350.0 * 140.0 / 4095.0) / 10.0;
        CHECK(fabs(old_ph - (double)sf_ph_from_counts(&cal, 2350)) > 2.0,
              "the old mapping should be far off; it gave %.2f", old_ph);
    }

    /* Implausible calibrations are rejected rather than used. */
    sf_ph_calibration_clear(&cal);
    cal.have_low = cal.have_high = true;
    cal.counts_low = 2600;
    cal.counts_high = 2590; /* 3.5 counts per pH unit: not a working probe */
    CHECK(!sf_ph_calibration_is_valid(&cal),
          "a near-flat response must be rejected");

    cal.counts_high = 2600; /* no response at all */
    CHECK(!sf_ph_calibration_is_valid(&cal),
          "an identical pair must be rejected");

    cal.counts_high = 0; /* 912 counts/pH: impossible on a 12-bit ADC */
    CHECK(!sf_ph_calibration_is_valid(&cal),
          "an impossibly steep response must be rejected");

    /* Non-inverting boards are fine too. */
    sf_ph_calibration_clear(&cal);
    cal.have_low = cal.have_high = true;
    cal.counts_low = 1500;
    cal.counts_high = 2000;
    CHECK(sf_ph_calibration_is_valid(&cal),
          "a non-inverting board should calibrate");
    CHECK(CLOSE(sf_ph_from_counts(&cal, 2000), 6.86, 0.01),
          "non-inverting high buffer reads %.3f",
          (double)sf_ph_from_counts(&cal, 2000));

    /* Out-of-range counts clamp rather than return nonsense. */
    CHECK(sf_ph_from_counts(&cal, -5000) >= 0.0f, "pH must not go negative");
    CHECK(sf_ph_from_counts(&cal, 400000) <= 14.0f, "pH must not exceed 14");
}

/* -------------------------------------------------------------------- */
static void test_relay_is_time_proportioned(void)
{
    sf_relay_t r;
    uint32_t t;
    uint32_t on_ms = 0u;
    int transitions = 0;
    bool prev;

    printf("heater relay\n");

    sf_relay_init(&r, SF_RELAY_WINDOW_MS, SF_RELAY_MIN_DWELL_MS);
    prev = false;

    /* 40% duty over ten windows, sampled every millisecond. */
    for (t = 0; t < 10u * SF_RELAY_WINDOW_MS; t++) {
        bool on = sf_relay_update(&r, 0.4f, t);
        if (on) {
            on_ms++;
        }
        if (on != prev) {
            transitions++;
            prev = on;
        }
    }
    CHECK(CLOSE((double)on_ms / (10.0 * SF_RELAY_WINDOW_MS), 0.40, 0.02),
          "40%% duty delivered %.1f%%",
          100.0 * (double)on_ms / (10.0 * SF_RELAY_WINDOW_MS));

    /* The point of the fix: a mechanical relay must switch a handful of times
     * over 20 seconds, not thousands. analogWrite() at ~1 kHz would have
     * asked for 20,000 transitions. */
    CHECK(transitions <= 22, "%d transitions in ten windows", transitions);
    CHECK(transitions >= 2, "the relay should actually cycle; %d transitions",
          transitions);

    /* Each dwell must be long enough for the armature. */
    {
        uint32_t last = 0u;
        uint32_t shortest = 0xFFFFFFFFu;
        sf_relay_init(&r, SF_RELAY_WINDOW_MS, SF_RELAY_MIN_DWELL_MS);
        prev = sf_relay_update(&r, 0.4f, 0u);
        for (t = 1u; t < 10u * SF_RELAY_WINDOW_MS; t++) {
            bool on = sf_relay_update(&r, 0.4f, t);
            if (on != prev) {
                if (t - last < shortest) {
                    shortest = t - last;
                }
                last = t;
                prev = on;
            }
        }
        CHECK(shortest >= SF_RELAY_MIN_DWELL_MS,
              "shortest dwell was %u ms, minimum is %u", shortest,
              SF_RELAY_MIN_DWELL_MS);
    }

    /* Extremes are steady states, not chatter. */
    sf_relay_init(&r, SF_RELAY_WINDOW_MS, SF_RELAY_MIN_DWELL_MS);
    for (t = 0; t < 4u * SF_RELAY_WINDOW_MS; t += 10u) {
        CHECK(!sf_relay_update(&r, 0.0f, t), "0%% duty switched on at %u", t);
    }
    sf_relay_init(&r, SF_RELAY_WINDOW_MS, SF_RELAY_MIN_DWELL_MS);
    for (t = 0; t < 4u * SF_RELAY_WINDOW_MS; t += 10u) {
        sf_relay_update(&r, 1.0f, t);
    }
    CHECK(r.on, "100%% duty should leave the relay on");

    /* A duty too small to honour the dwell is off, not a 1 ms pulse. */
    sf_relay_init(&r, SF_RELAY_WINDOW_MS, SF_RELAY_MIN_DWELL_MS);
    for (t = 0; t < 4u * SF_RELAY_WINDOW_MS; t += 5u) {
        CHECK(!sf_relay_update(&r, 0.01f, t),
              "1%% duty (20 ms) should stay off at %u", t);
    }

    sf_relay_force_off(&r, 0u);
    CHECK(!r.on, "force_off must turn the relay off");
}

/* -------------------------------------------------------------------- */
static void test_overtemperature_cutoff_is_independent_of_the_pid(void)
{
    sf_interlock_t lk;

    printf("over-temperature interlock\n");

    sf_interlock_init(&lk);
    CHECK(sf_interlock_update(&lk, 37.0f, true, 0u),
          "37 C must be permitted");
    CHECK(sf_interlock_update(&lk, 44.9f, true, 1000u),
          "44.9 C must still be permitted");

    CHECK(!sf_interlock_update(&lk, 45.0f, true, 2000u),
          "45.0 C must cut the heater");
    CHECK(lk.reason == SF_TEMP_FAULT_OVER, "reason is %s",
          sf_temp_fault_name(lk.reason));

    /* Latching: cooling down does not re-arm it. */
    CHECK(!sf_interlock_update(&lk, 37.0f, true, 3000u),
          "the trip must latch after the liquid cools");
    CHECK(!sf_interlock_update(&lk, 20.0f, true, 600000u),
          "the trip must still latch ten minutes later");

    sf_interlock_reset(&lk, 601000u);
    CHECK(sf_interlock_update(&lk, 37.0f, true, 602000u),
          "an explicit reset must re-arm the heater");

    /* A disconnected probe: DallasTemperature returns -127. The old firmware
     * skipped Compute() and left the last heaterOutput on the relay. */
    sf_interlock_init(&lk);
    CHECK(sf_interlock_update(&lk, 37.0f, true, 0u), "start permitted");
    CHECK(!sf_interlock_update(&lk, -127.0f, true, 100u),
          "a disconnected probe must cut the heater at once");
    CHECK(!lk.tripped, "one bad reading should not latch yet");
    /* Sustained, it latches. */
    CHECK(!sf_interlock_update(&lk, -127.0f, true, 100u + SF_TEMP_STALE_MS),
          "a sustained fault must keep the heater off");
    CHECK(lk.tripped, "a sustained fault must latch");

    /* A driver-level failure counts too. */
    sf_interlock_init(&lk);
    sf_interlock_update(&lk, 37.0f, true, 0u);
    CHECK(!sf_interlock_update(&lk, 37.0f, false, 100u),
          "a failed conversion must not be treated as 37 C");

    /* NaN is a fault, not a temperature. */
    sf_interlock_init(&lk);
    sf_interlock_update(&lk, 37.0f, true, 0u);
    CHECK(!sf_interlock_update(&lk, (float)NAN, true, 100u),
          "NaN must cut the heater");
    CHECK(!sf_temperature_in_range((float)NAN), "NaN must not be in range");

    /* 85 C is the DS18B20's classic parasitic-power reset value and a real
     * reading; either way it is over the cutoff. */
    sf_interlock_init(&lk);
    CHECK(!sf_interlock_update(&lk, 85.0f, true, 0u),
          "85 C must cut the heater");

    /* Setpoints arriving over MQTT are bounded. */
    CHECK(sf_temp_setpoint_is_valid(37.0f), "37 C is a valid setpoint");
    CHECK(!sf_temp_setpoint_is_valid(370.0f),
          "370 C must be rejected as a setpoint");
    CHECK(!sf_temp_setpoint_is_valid(SF_TEMP_CUTOFF_C),
          "a setpoint at the cutoff must be rejected");
    CHECK(!sf_temp_setpoint_is_valid(-5.0f), "-5 C must be rejected");
    CHECK(sf_ph_setpoint_is_valid(5.8f), "pH 5.8 is valid");
    CHECK(sf_ph_setpoint_is_valid(6.4f), "pH 6.4 is valid");
    CHECK(!sf_ph_setpoint_is_valid(0.0f), "pH 0 must be rejected");
    CHECK(!sf_ph_setpoint_is_valid(14.0f), "pH 14 must be rejected");
}

/* -------------------------------------------------------------------- */
static void test_doser_waits_for_mixing(void)
{
    sf_doser_t d;
    uint32_t t;
    int doses = 0;
    bool prev = false;

    printf("pH dosing rate limit\n");

    sf_doser_init(&d);
    /* Ask for acid continuously for five minutes. */
    for (t = 0; t < 300000u; t += 10u) {
        bool flowing = sf_doser_update(&d, true, t);
        if (flowing && !prev) {
            doses++;
        }
        prev = flowing;
    }
    /* 300 s / 30.5 s per cycle = 10 doses, not 30,000 control iterations of
     * continuous pumping. */
    CHECK(doses >= 9 && doses <= 11, "%d doses in five minutes", doses);

    sf_doser_init(&d);
    CHECK(!sf_doser_update(&d, false, 0u),
          "no request means no dose");
    CHECK(sf_doser_update(&d, true, 1000u), "the first dose starts at once");
    CHECK(sf_doser_update(&d, true, 1000u + SF_DOSE_MS - 1u),
          "the dose runs for its full length");
    CHECK(!sf_doser_update(&d, true, 1000u + SF_DOSE_MS),
          "the dose ends on time");
    CHECK(!sf_doser_update(&d, true, 1000u + SF_DOSE_MS + 1000u),
          "the next dose waits for the mixing dwell");
    CHECK(sf_doser_update(&d, true,
                          1000u + SF_DOSE_MS + SF_DOSE_DWELL_MS + 1u),
          "the next dose comes after the dwell");
}

/* -------------------------------------------------------------------- */
int main(void)
{
    printf("=== Symbiotic Factory firmware control logic ===\n");
    test_led_frequency_is_not_halved();
    test_ph_requires_two_point_calibration();
    test_relay_is_time_proportioned();
    test_overtemperature_cutoff_is_independent_of_the_pid();
    test_doser_waits_for_mixing();

    printf("\n%d checks, %d failures\n", checks, failures);
    if (failures == 0) {
        printf("OK — but note: NOT VERIFIED ON HARDWARE.\n");
    }
    return failures == 0 ? 0 : 1;
}
