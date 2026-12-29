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
static void test_fault_codes_say_which_fault_it_was(void)
{
    /* These two were inverted against the enum's own comments, and nothing
     * caught it because the suite never asserted either code --
     * sf_temp_fault_name() was the one function no test ever entered. Whoever
     * reads the fault has to decide whether to re-seat a connector or replace a
     * sensor, and the firmware was telling them the opposite of the truth. */
    sf_interlock_t lk;
    uint32_t t;

    /* Driver failure: no successful conversion -> STALE. */
    sf_interlock_init(&lk);
    for (t = 0u; t <= SF_TEMP_STALE_MS + 100u; t += 100u) {
        (void)sf_interlock_update(&lk, 25.0f, false, t);
    }
    CHECK(lk.tripped, "a dead driver must trip the interlock");
    CHECK(lk.reason == SF_TEMP_FAULT_STALE,
          "a dead driver is STALE, not %s", sf_temp_fault_name(lk.reason));

    /* Driver fine, value nonsense -> RANGE. */
    sf_interlock_init(&lk);
    for (t = 0u; t <= SF_TEMP_STALE_MS + 100u; t += 100u) {
        (void)sf_interlock_update(&lk, -200.0f, true, t);
    }
    CHECK(lk.tripped, "an out-of-range reading must trip the interlock");
    CHECK(lk.reason == SF_TEMP_FAULT_RANGE,
          "a nonsense value is RANGE, not %s", sf_temp_fault_name(lk.reason));

    /* Above the cutoff -> OVER, and it must outrank the others. */
    sf_interlock_init(&lk);
    (void)sf_interlock_update(&lk, SF_TEMP_CUTOFF_C + 1.0f, true, 0u);
    CHECK(lk.reason == SF_TEMP_FAULT_OVER,
          "over the cutoff is OVER, not %s", sf_temp_fault_name(lk.reason));

    /* NaN fails the range test; the driver said it was fine, so RANGE. */
    sf_interlock_init(&lk);
    for (t = 0u; t <= SF_TEMP_STALE_MS + 100u; t += 100u) {
        (void)sf_interlock_update(&lk, NAN, true, t);
    }
    CHECK(lk.reason == SF_TEMP_FAULT_RANGE, "NaN is a RANGE fault");

    /* Above 125 C but below the cutoff is outside what a DS18B20 can report. */
    sf_interlock_init(&lk);
    for (t = 0u; t <= SF_TEMP_STALE_MS + 100u; t += 100u) {
        (void)sf_interlock_update(&lk, 126.0f, true, t);
    }
    CHECK(lk.tripped, "126 C is not a reading a DS18B20 can produce");

    /* Every name is reachable and distinct -- this function had zero coverage. */
    CHECK(strcmp(sf_temp_fault_name(SF_TEMP_OK), "OK") == 0, "OK name");
    CHECK(strcmp(sf_temp_fault_name(SF_TEMP_FAULT_RANGE),
                 sf_temp_fault_name(SF_TEMP_FAULT_STALE)) != 0,
          "RANGE and STALE must not share a name");
    CHECK(strlen(sf_temp_fault_name(SF_TEMP_FAULT_OVER)) > 0, "OVER name");
    CHECK(strlen(sf_temp_fault_name((sf_temp_fault_t)99)) > 0,
          "an unknown code still names itself");
}

/* -------------------------------------------------------------------- */
static void test_interlock_error_branches(void)
{
    /* gcov showed 13 branch outcomes never taken, every one an error path or a
     * clamp -- the parts that only run when something is already wrong. */
    sf_interlock_t lk;
    sf_relay_t r;
    uint32_t t;

    /* A single dropped conversion is not a fault, but it is not a licence to
     * heat either. */
    sf_interlock_init(&lk);
    CHECK(sf_interlock_update(&lk, 30.0f, true, 0u), "a good reading permits heat");
    CHECK(!sf_interlock_update(&lk, 30.0f, false, 100u),
          "one dropped conversion holds the heater off");
    CHECK(!lk.tripped, "but does not latch");
    CHECK(sf_interlock_update(&lk, 30.0f, true, 200u), "and recovers");

    /* Re-trip while already latched must not overwrite the first reason: the
     * first fault is the one worth knowing. */
    sf_interlock_init(&lk);
    (void)sf_interlock_update(&lk, SF_TEMP_CUTOFF_C + 1.0f, true, 0u);
    CHECK(lk.reason == SF_TEMP_FAULT_OVER, "latched on OVER");
    for (t = 100u; t <= SF_TEMP_STALE_MS + 1000u; t += 100u) {
        (void)sf_interlock_update(&lk, -200.0f, true, t);
    }
    CHECK(lk.reason == SF_TEMP_FAULT_OVER,
          "a later fault must not rewrite the latched reason (now %s)",
          sf_temp_fault_name(lk.reason));
    CHECK(lk.tripped_at_ms == 0u, "nor the time it tripped");

    /* A latched interlock stays latched through any number of good readings. */
    for (t = SF_TEMP_STALE_MS + 1000u; t < SF_TEMP_STALE_MS + 60000u; t += 1000u) {
        CHECK(!sf_interlock_update(&lk, 30.0f, true, t),
              "a latched interlock does not clear itself");
    }
    sf_interlock_reset(&lk, 0u);
    CHECK(sf_interlock_update(&lk, 30.0f, true, 1000u),
          "only a human reset clears it");

    /* sf_relay_force_off on a relay that is already open. */
    sf_relay_init(&r, SF_RELAY_WINDOW_MS, SF_RELAY_MIN_DWELL_MS);
    sf_relay_force_off(&r, 0u);
    CHECK(!r.on, "force_off on an open relay leaves it open");
    sf_relay_force_off(&r, 100u);
    CHECK(!r.on, "and again");
    /* ...and on one that is closed. */
    sf_relay_init(&r, SF_RELAY_WINDOW_MS, SF_RELAY_MIN_DWELL_MS);
    (void)sf_relay_update(&r, 1.0f, 0u);   /* first call starts the window */
    (void)sf_relay_update(&r, 1.0f, SF_RELAY_MIN_DWELL_MS + 1u);
    CHECK(r.on, "full duty closes the relay once the dwell allows the edge");
    sf_relay_force_off(&r, SF_RELAY_MIN_DWELL_MS + 2u);
    CHECK(!r.on, "force_off opens a closed relay regardless of dwell");

    /* Duty outside [0, 1], including NaN. */
    sf_relay_init(&r, SF_RELAY_WINDOW_MS, SF_RELAY_MIN_DWELL_MS);
    (void)sf_relay_update(&r, 5.0f, 0u);
    (void)sf_relay_update(&r, 5.0f, SF_RELAY_MIN_DWELL_MS + 1u);
    CHECK(r.on, "duty above 1 clamps to on, not to something undefined");
    sf_relay_init(&r, SF_RELAY_WINDOW_MS, SF_RELAY_MIN_DWELL_MS);
    CHECK(!sf_relay_update(&r, -3.0f, 0u), "duty below 0 clamps to off");
    sf_relay_init(&r, SF_RELAY_WINDOW_MS, SF_RELAY_MIN_DWELL_MS);
    CHECK(!sf_relay_update(&r, NAN, 0u), "a NaN duty must not energise anything");

    /* Frequency outside the accepted band, and a rejected calibration. */
    /* sf_led_half_period_us CLAMPS an out-of-band frequency into the valid
     * band -- deliberately, so a nonsense setpoint becomes the slowest safe
     * blink rather than a division by zero. It is the deliverability helpers
     * that refuse to answer. */
    CHECK(sf_led_half_period_us(0.0f) == sf_led_half_period_us(SF_LED_MIN_HZ),
          "0 Hz clamps to the minimum rather than dividing by zero");
    CHECK(sf_led_half_period_us(-5.0f) == sf_led_half_period_us(SF_LED_MIN_HZ),
          "and so does a negative frequency");
    CHECK(sf_led_max_loop_period_us(0.0f) == 0u,
          "but 0 Hz has no loop-period requirement");
    CHECK(sf_led_max_loop_period_us(-5.0f) == 0u, "nor does a negative one");
    CHECK(sf_led_max_loop_period_us(NAN) == 0u, "nor does NaN");
    CHECK(!sf_temp_setpoint_is_valid(-50.0f), "a setpoint below freezing");
    CHECK(!sf_temp_setpoint_is_valid(500.0f), "a setpoint above the cutoff");
    CHECK(!sf_temp_setpoint_is_valid(NAN), "a NaN setpoint");
}

/* -------------------------------------------------------------------- */
static void test_ph_counts_plausibility(void)
{
    /* A disconnected ADC rails to 0 or full scale. sf_ph_from_counts clamps
     * its RESULT to [0, 14], so both came out as a clean pH 0.00 or pH 14.00 --
     * inside the band the doser accepts, and an unambiguous instruction to dose
     * in one direction forever. */
    sf_ph_calibration_t cal;
    sf_ph_calibration_clear(&cal);
    CHECK(!sf_ph_counts_plausible(&cal, 2350),
          "nothing is plausible without a calibration");

    /* The same realistic inverting board as above: pH 4.01 -> 2600 counts,
     * pH 6.86 -> 2100, so the span is 500 counts. */
    cal.counts_low = 2600;
    cal.have_low = true;
    cal.counts_high = 2100;
    cal.have_high = true;
    CHECK(sf_ph_calibration_is_valid(&cal), "two points calibrate");

    CHECK(sf_ph_counts_plausible(&cal, 2350), "mid-span is plausible");
    CHECK(sf_ph_counts_plausible(&cal, 2600), "the low buffer is plausible");
    CHECK(sf_ph_counts_plausible(&cal, 2100), "the high buffer is plausible");
    CHECK(sf_ph_counts_plausible(&cal, 2800), "a little outside is still a pH");

    CHECK(!sf_ph_counts_plausible(&cal, 0),
          "a railed-low ADC is not a pH 14 reading");
    CHECK(!sf_ph_counts_plausible(&cal, 4095),
          "a railed-high ADC is not a pH 0 reading");
    CHECK(!sf_ph_counts_plausible(&cal, -1), "a negative count is not a reading");

    /* And the thing that made this dangerous: the clamp hides it. */
    CHECK(CLOSE(sf_ph_from_counts(&cal, 0), 14.0, 0.01),
          "a railed ADC still yields a confident pH %.2f",
          (double)sf_ph_from_counts(&cal, 0));
    CHECK(CLOSE(sf_ph_from_counts(&cal, 4095), 0.0, 0.01),
          "and so does the other rail");
}

/* -------------------------------------------------------------------- */
static void test_dose_guard_latches(void)
{
    sf_dose_guard_t g;
    bool a, b;
    uint32_t i;

    /* Normal operation is not obstructed. */
    sf_dose_guard_init(&g);
    CHECK(sf_dose_guard_update(&g, 5.5f, true, true, false, &a, &b, 1000u),
          "a trustworthy reading permits dosing");
    CHECK(a && !b, "and passes the requested direction through");
    CHECK(!sf_dose_guard_locked(&g), "without latching");

    /* An untrustworthy reading permits nothing. */
    sf_dose_guard_init(&g);
    CHECK(!sf_dose_guard_update(&g, 0.0f, false, true, false, &a, &b, 1000u),
          "a railed probe must not dose");
    CHECK(!a && !b, "and nothing is allowed through");
    CHECK(sf_dose_guard_locked(&g), "and it latches");
    CHECK(g.reason == SF_DOSE_LOCK_UNTRUSTWORTHY, "named %s",
          sf_dose_lock_name(g.reason));
    CHECK(!sf_dose_guard_update(&g, 5.5f, true, false, false, &a, &b, 90000u),
          "a latched guard does not clear itself when the probe recovers");
    sf_dose_guard_reset(&g);
    CHECK(sf_dose_guard_update(&g, 5.5f, true, true, false, &a, &b, 91000u),
          "only a human reset clears it");

    /* Both directions at once is a controller fault, not a tie. */
    sf_dose_guard_init(&g);
    CHECK(!sf_dose_guard_update(&g, 5.5f, true, true, true, &a, &b, 0u),
          "acid and base at once must not dose");
    CHECK(g.reason == SF_DOSE_LOCK_BOTH_WANTED, "named %s",
          sf_dose_lock_name(g.reason));

    /* An empty reagent bottle: paced doses, forever, pH never moves. This is
     * the case the pacing logic cannot see, because every dose it allows is
     * correctly spaced. */
    sf_dose_guard_init(&g);
    for (i = 0u; i < SF_DOSE_MAX_UNRESPONSIVE + 2u; i++) {
        uint32_t t = 1000u + i * (SF_DOSE_MS + SF_DOSE_DWELL_MS);
        if (!sf_dose_guard_update(&g, 5.50f, true, true, false, &a, &b, t)) {
            break;
        }
        sf_dose_guard_note_dose(&g, true);
    }
    CHECK(sf_dose_guard_locked(&g),
          "dosing with no pH response must eventually lock out");
    CHECK(g.reason == SF_DOSE_LOCK_UNRESPONSIVE, "named %s",
          sf_dose_lock_name(g.reason));

    /* A working reagent line is never locked out, however long it runs. */
    sf_dose_guard_init(&g);
    {
        float ph = 7.00f;
        for (i = 0u; i < SF_DOSE_MAX_UNRESPONSIVE * 4u; i++) {
            uint32_t t = 1000u + i * (SF_DOSE_MS + SF_DOSE_DWELL_MS);
            CHECK(sf_dose_guard_update(&g, ph, true, true, false, &a, &b, t),
                  "a responding line must not lock out (dose %u, pH %.2f)",
                  (unsigned)i, (double)ph);
            if (sf_dose_guard_locked(&g)) {
                break;
            }
            sf_dose_guard_note_dose(&g, true);
            ph -= 0.06f;   /* acid working, just over the response threshold */
        }
    }
    CHECK(!sf_dose_guard_locked(&g), "a responding line is never locked out");

    /* Budget: even a responding line cannot dose without end. */
    sf_dose_guard_init(&g);
    {
        /* One direction throughout, but with the pH responding every time, so
         * the unresponsive counter keeps resetting and ONLY the budget can
         * stop it. Flipping direction instead would halve the per-direction
         * count and never reach the budget -- which is correct behaviour, since
         * a line that works in both directions is not running away. */
        float ph = 12.0f;
        for (i = 0u; i < SF_DOSE_BUDGET + 5u; i++) {
            if (!sf_dose_guard_update(&g, ph, true, true, false, &a, &b,
                                      1000u + i * 1000u)) {
                break;
            }
            sf_dose_guard_note_dose(&g, true);
            ph -= 0.10f;   /* responding, so only the budget is in play */
        }
    }
    CHECK(sf_dose_guard_locked(&g), "the cumulative budget must bite");
    CHECK(g.reason == SF_DOSE_LOCK_BUDGET, "named %s",
          sf_dose_lock_name(g.reason));

    /* Declined requests must not spend budget: note_dose is only called on a
     * delivered dose, so a request during the dwell costs nothing. */
    sf_dose_guard_init(&g);
    for (i = 0u; i < 500u; i++) {
        (void)sf_dose_guard_update(&g, 5.5f, true, true, false, &a, &b,
                                   1000u + i * 10u);
    }
    CHECK(!sf_dose_guard_locked(&g),
          "requests the doser declines must not spend budget or patience");
    CHECK(g.acid_doses == 0u, "no doses were delivered");

    /* Every lock name is reachable and distinct. */
    CHECK(strcmp(sf_dose_lock_name(SF_DOSE_OK), "OK") == 0, "OK");
    CHECK(strcmp(sf_dose_lock_name(SF_DOSE_LOCK_BUDGET),
                 sf_dose_lock_name(SF_DOSE_LOCK_UNRESPONSIVE)) != 0,
          "distinct names");
    CHECK(strlen(sf_dose_lock_name(SF_DOSE_LOCK_BOTH_WANTED)) > 0, "BOTH");
    CHECK(strlen(sf_dose_lock_name((sf_dose_lock_t)99)) > 0, "unknown");
}

/* -------------------------------------------------------------------- */
static void test_dose_guard_survives_a_millis_wrap(void)
{
    /* Same posture as the rest of this file: unsigned subtraction, exercised
     * across the 32-bit rollover rather than assumed correct. */
    sf_dose_guard_t g;
    bool a, b;
    uint32_t t, start = 0xFFFFFF00u;
    unsigned permitted = 0u;

    sf_dose_guard_init(&g);
    for (t = start; t != start + 2000u; t += 100u) {
        if (sf_dose_guard_update(&g, 5.5f, true, false, false, &a, &b, t)) {
            permitted++;
        }
    }
    CHECK(permitted > 0u, "the guard keeps working across a millis() wrap");
    CHECK(!sf_dose_guard_locked(&g),
          "and a wrap is not itself a fault (reason %s)",
          sf_dose_lock_name(g.reason));
}

/* -------------------------------------------------------------------- */
static void test_led_frequency_needs_a_fast_enough_loop(void)
{
    /* The pulser toggles at most once per call and a cycle is two toggles, so
     * the loop must come round twice per cycle. Nothing modelled this, which is
     * how a 750 ms blocking temperature conversion in the same loop reduced a
     * configured 25 Hz to about 0.67 Hz with no test noticing. */
    const uint32_t blocking_loop_us = 750000u;  /* the 12-bit conversion */
    const uint32_t fast_loop_us = 2000u;        /* a loop that does not block */

    CHECK(sf_led_max_loop_period_us(25.0f) == 20000u,
          "25 Hz needs the loop round every 20 ms, got %u",
          (unsigned)sf_led_max_loop_period_us(25.0f));

    CHECK(!sf_led_frequency_deliverable(25.0f, blocking_loop_us),
          "25 Hz is NOT deliverable from a loop that blocks for 750 ms");
    CHECK(CLOSE(sf_led_delivered_hz(25.0f, blocking_loop_us), 0.667, 0.01),
          "such a loop delivers %.3f Hz, not 25",
          (double)sf_led_delivered_hz(25.0f, blocking_loop_us));

    CHECK(sf_led_frequency_deliverable(25.0f, fast_loop_us),
          "25 Hz is deliverable once the conversion stops blocking");
    CHECK(CLOSE(sf_led_delivered_hz(25.0f, fast_loop_us), 25.0, 0.001),
          "and then it is actually 25 Hz");

    /* The whole configured range, against both loops. */
    {
        const float hz[] = {1.0f, 5.0f, 25.0f, 50.0f, 100.0f};
        size_t i;
        for (i = 0; i < sizeof(hz) / sizeof(hz[0]); i++) {
            CHECK(sf_led_frequency_deliverable(hz[i], fast_loop_us),
                  "%.0f Hz must be deliverable from a 2 ms loop", (double)hz[i]);
            CHECK(sf_led_delivered_hz(hz[i], blocking_loop_us) < 1.0f,
                  "%.0f Hz collapses below 1 Hz on a blocking loop", (double)hz[i]);
        }
    }

    CHECK(!sf_led_frequency_deliverable(0.0f, fast_loop_us),
          "0 Hz is not a frequency to deliver");
    CHECK(!sf_led_frequency_deliverable(NAN, fast_loop_us), "nor is NaN");
    CHECK(!sf_led_frequency_deliverable(SF_LED_MAX_HZ + 1.0f, fast_loop_us),
          "nor is one above the configured maximum");
    CHECK(sf_led_delivered_hz(25.0f, 0u) == 0.0f, "a zero loop period delivers nothing");
    CHECK(sf_led_delivered_hz(0.0f, fast_loop_us) == 0.0f, "nor does 0 Hz");
}


/* -------------------------------------------------------------------- */
static void test_remaining_error_paths(void)
{
    /* The last branches gcov reported as never taken. Each is a real path, not
     * coverage for its own sake: a non-inverting probe board, the budget
     * window rolling over, and the base-side of every acid-side check. */
    sf_ph_calibration_t cal;
    sf_dose_guard_t g;
    bool a, b;
    uint32_t i;

    /* The upper frequency clamp. */
    CHECK(sf_led_half_period_us(SF_LED_MAX_HZ + 500.0f)
              == sf_led_half_period_us(SF_LED_MAX_HZ),
          "a frequency above the maximum clamps to it");
    CHECK(sf_led_actual_hz(0u) == 0.0f, "a zero half period is no frequency");

    /* Two buffers at the same counts is not a calibration: the slope would be
     * a division by zero. */
    sf_ph_calibration_clear(&cal);
    cal.counts_low = 2300;
    cal.have_low = true;
    cal.counts_high = 2300;
    cal.have_high = true;
    CHECK(!sf_ph_calibration_is_valid(&cal),
          "two buffers reading the same counts must not calibrate");
    CHECK(sf_ph_counts_per_unit(&cal) == 0.0f, "and the slope is refused");
    CHECK(!sf_ph_counts_plausible(&cal, 2300),
          "nothing is plausible on an invalid calibration");

    /* A NON-INVERTING board: counts rise with pH, so counts_low < counts_high.
     * The span arithmetic has to cope with either sign. */
    sf_ph_calibration_clear(&cal);
    cal.counts_low = 1200;      /* pH 4.01 */
    cal.have_low = true;
    cal.counts_high = 1700;     /* pH 6.86 */
    cal.have_high = true;
    CHECK(sf_ph_calibration_is_valid(&cal), "a non-inverting board calibrates");
    CHECK(sf_ph_counts_per_unit(&cal) > 0.0f, "with a positive slope");
    CHECK(sf_ph_counts_plausible(&cal, 1450), "mid-span is plausible");
    CHECK(!sf_ph_counts_plausible(&cal, 0), "and a rail is still a rail");
    CHECK(!sf_ph_counts_plausible(&cal, 4095), "at either end");

    /* The budget window rolls over, and an hour later the allowance is back. */
    sf_dose_guard_init(&g);
    {
        /* pH must respond, or the unresponsive lock trips at
         * SF_DOSE_MAX_UNRESPONSIVE and the budget is never reached -- which is
         * the correct precedence, and exactly what caught this test out. */
        float ph = 12.0f;
        for (i = 0u; i < SF_DOSE_BUDGET; i++) {
            (void)sf_dose_guard_update(&g, ph, true, true, false, &a, &b, 1000u);
            sf_dose_guard_note_dose(&g, true);
            ph -= 0.10f;
        }
        CHECK(g.acid_doses == SF_DOSE_BUDGET, "the window is spent (%lu doses)",
              (unsigned long)g.acid_doses);
        CHECK(!sf_dose_guard_locked(&g),
              "spending the budget is not itself a lockout (%s)",
              sf_dose_lock_name(g.reason));
        CHECK(sf_dose_guard_update(&g, ph, true, true, false, &a, &b,
                                   1000u + SF_DOSE_BUDGET_WINDOW_MS + 1u),
              "an hour later the budget window has rolled over");
        CHECK(g.acid_doses == 0u, "and the count restarted");
    }

    /* The base side of the budget, which the acid tests never reach. */
    sf_dose_guard_init(&g);
    {
        float ph = 2.0f;
        for (i = 0u; i < SF_DOSE_BUDGET + 5u; i++) {
            if (!sf_dose_guard_update(&g, ph, true, false, true, &a, &b,
                                      1000u + i * 1000u)) {
                break;
            }
            CHECK(b && !a, "base requests pass through as base");
            sf_dose_guard_note_dose(&g, false);
            ph += 0.10f;   /* base working, so only the budget is in play */
        }
    }
    CHECK(sf_dose_guard_locked(&g), "the base budget bites too");
    CHECK(g.reason == SF_DOSE_LOCK_BUDGET, "named %s",
          sf_dose_lock_name(g.reason));
    CHECK(g.base_doses >= SF_DOSE_BUDGET, "and it counted base doses");

    /* An untrustworthy reading with nothing requested is not a fault: the
     * probe can fail while the culture happens to be at setpoint. */
    sf_dose_guard_init(&g);
    CHECK(!sf_dose_guard_update(&g, 0.0f, false, false, false, &a, &b, 0u),
          "an untrustworthy reading never permits dosing");
    CHECK(!sf_dose_guard_locked(&g),
          "but a bad probe with nothing requested is not itself a lockout");

    CHECK(strcmp(sf_dose_lock_name(SF_DOSE_LOCK_UNTRUSTWORTHY),
                 "UNTRUSTWORTHY_READING") == 0, "the untrustworthy name");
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
    test_fault_codes_say_which_fault_it_was();
    test_interlock_error_branches();
    test_ph_counts_plausibility();
    test_dose_guard_latches();
    test_dose_guard_survives_a_millis_wrap();
    test_led_frequency_needs_a_fast_enough_loop();
    test_remaining_error_paths();

    printf("\n%d checks, %d failures\n", checks, failures);
    if (failures == 0) {
        printf("OK — but note: NOT VERIFIED ON HARDWARE.\n");
    }
    return failures == 0 ? 0 : 1;
}
