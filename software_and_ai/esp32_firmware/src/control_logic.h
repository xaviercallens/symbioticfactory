/*
 * control_logic.h — the decisions the Symbiotic Factory firmware makes,
 * with none of the hardware it makes them about.
 * License: GNU GPLv3
 *
 * Everything here is deliberately free of <Arduino.h>: no pins, no millis(),
 * no Serial, no floating hardware state. Timestamps and sensor readings come
 * in as arguments and decisions come out as return values, so the same code
 * that runs on the ESP32 can be compiled and tested on a workstation. The
 * file is written to compile both as C99 and as C++ for exactly that reason.
 *
 * It exists because every defect this module fixes was a logic defect that
 * no amount of staring at hardware would have found:
 *
 *   * the LED strip ran at half the requested frequency, because the pulse
 *     interval was computed as a full period and then used as a half period;
 *   * the heater was driven with analogWrite() — ~1 kHz PWM — into a
 *     mechanical relay;
 *   * pH was read through an invented straight line from ADC counts to pH,
 *     and dosing pumps were actuated from it;
 *   * the only thing standing between the fermenter and a runaway heater was
 *     a PID loop's own output.
 *
 * ⚠️ NONE OF THIS HAS BEEN RUN ON HARDWARE. It is checked by host-compiled
 * unit tests (test/test_control_logic.c) and nothing else. A software
 * interlock is also not a safety device: see sf_interlock_update().
 */

#ifndef SF_CONTROL_LOGIC_H
#define SF_CONTROL_LOGIC_H

#include <stdbool.h>
#include <stdint.h>

/* ---------------------------------------------------------------------- */
/* MODULE II (WATER) — flashing-light pulse timing                         */
/* ---------------------------------------------------------------------- */

/* The flashing-light effect is a light/dark *cycle*: one full cycle is one
 * ON phase plus one OFF phase. The previous firmware toggled the strip every
 * `1000 / f` milliseconds, which makes the cycle twice that long and the
 * delivered frequency f/2 — the documented 25 Hz setpoint was really 12.5 Hz.
 *
 * It also held the interval in an `unsigned long`, so 1000/30 = 33.33 became
 * 33 and the error grew with frequency. Microseconds and an explicit half
 * period fix both: at 100 Hz the half period is 5000 µs exactly, where the
 * old code had 10 ms of integer interval and delivered 50 Hz.
 */
#define SF_LED_MIN_HZ 0.5f
#define SF_LED_MAX_HZ 100.0f

static inline bool sf_led_frequency_is_valid(float hz)
{
    return hz >= SF_LED_MIN_HZ && hz <= SF_LED_MAX_HZ;
}

/* Microseconds the strip should stay in each phase to deliver `hz` full
 * light/dark cycles per second. */
static inline uint32_t sf_led_half_period_us(float hz)
{
    if (hz < SF_LED_MIN_HZ) {
        hz = SF_LED_MIN_HZ;
    }
    if (hz > SF_LED_MAX_HZ) {
        hz = SF_LED_MAX_HZ;
    }
    return (uint32_t)(500000.0f / hz + 0.5f);
}

/* The frequency a given half period actually delivers — used by the tests to
 * show that what goes in comes out. */
static inline float sf_led_actual_hz(uint32_t half_period_us)
{
    if (half_period_us == 0u) {
        return 0.0f;
    }
    return 500000.0f / (float)half_period_us;
}

/* Writing 60 WS2812B pixels takes 60 x 24 bits at 800 kHz = 1.8 ms with
 * interrupts disabled. Above ~100 Hz that write is a large fraction of the
 * half period and the duty cycle stops being 50%, which is why SF_LED_MAX_HZ
 * is where it is. This is a limit of the strip, not of the arithmetic. */
#define SF_LED_STRIP_WRITE_US(num_leds) ((uint32_t)(num_leds) * 30u)

/* ---------------------------------------------------------------------- */
/* MODULE IV (FIRE) — pH probe calibration                                 */
/* ---------------------------------------------------------------------- */

/* The previous firmware read pH as
 *
 *     currentPh = map(analogRead(pin), 0, 4095, 0, 140) / 10.0;
 *
 * which asserts that 0 counts is pH 0 and full scale is pH 14. No pH probe
 * behaves that way. A glass electrode produces about -59 mV per pH unit at
 * 25 C around a near-zero offset at pH 7, a signal board shifts and scales
 * that by whatever its trimpot is set to, and the ESP32's own ADC is
 * markedly non-linear near both rails. The mapping above is off by whole pH
 * units, in a direction that depends on the board — and the firmware dosed
 * acid and base from it.
 *
 * Two buffers fix it: pH 4.01 and pH 6.86 (or 7.00) are the standard pair.
 * Until both have been measured, sf_ph_calibration_is_valid() is false and
 * the pumps must not run.
 */
#define SF_PH_BUFFER_LOW 4.01f
#define SF_PH_BUFFER_HIGH 6.86f

/* A pH unit must move the ADC by at least this many counts for the
 * calibration to be believable; below it the probe, the board or the wiring
 * is wrong and a tiny noise excursion would swing the reading by pH units. */
#define SF_PH_MIN_COUNTS_PER_UNIT 40.0f
/* And not more than this: 12 bits over 14 pH units cannot exceed ~290. */
#define SF_PH_MAX_COUNTS_PER_UNIT 600.0f

typedef struct {
    int32_t counts_low;  /* raw ADC at the low-pH buffer  */
    int32_t counts_high; /* raw ADC at the high-pH buffer */
    float ph_low;
    float ph_high;
    bool have_low;
    bool have_high;
} sf_ph_calibration_t;

static inline void sf_ph_calibration_clear(sf_ph_calibration_t *cal)
{
    cal->counts_low = 0;
    cal->counts_high = 0;
    cal->ph_low = SF_PH_BUFFER_LOW;
    cal->ph_high = SF_PH_BUFFER_HIGH;
    cal->have_low = false;
    cal->have_high = false;
}

/* Counts per pH unit; negative for the usual inverting signal boards. */
static inline float sf_ph_counts_per_unit(const sf_ph_calibration_t *cal)
{
    float dph = cal->ph_high - cal->ph_low;
    if (dph == 0.0f) {
        return 0.0f;
    }
    return ((float)(cal->counts_high - cal->counts_low)) / dph;
}

static inline bool sf_ph_calibration_is_valid(const sf_ph_calibration_t *cal)
{
    float slope;
    if (!cal->have_low || !cal->have_high) {
        return false;
    }
    if (cal->ph_high - cal->ph_low < 1.0f) {
        return false; /* the two buffers must actually differ */
    }
    slope = sf_ph_counts_per_unit(cal);
    if (slope < 0.0f) {
        slope = -slope;
    }
    return slope >= SF_PH_MIN_COUNTS_PER_UNIT &&
           slope <= SF_PH_MAX_COUNTS_PER_UNIT;
}

/* Returns pH, or -1.0 when the calibration is not usable. The caller must
 * check sf_ph_calibration_is_valid() before actuating anything; the
 * out-of-band return is a second line of defence, not the first. */
static inline float sf_ph_from_counts(const sf_ph_calibration_t *cal,
                                      int32_t counts)
{
    float slope, ph;
    if (!sf_ph_calibration_is_valid(cal)) {
        return -1.0f;
    }
    slope = sf_ph_counts_per_unit(cal);
    ph = cal->ph_low + ((float)(counts - cal->counts_low)) / slope;
    if (ph < 0.0f) {
        ph = 0.0f;
    }
    if (ph > 14.0f) {
        ph = 14.0f;
    }
    return ph;
}

/* ---------------------------------------------------------------------- */
/* MODULE IV (FIRE) — time-proportioned relay output                       */
/* ---------------------------------------------------------------------- */

/* The previous firmware did
 *
 *     analogWrite(HEATER_RELAY_PIN, heaterOutput);
 *
 * with a comment reading "Limit relay PWM to prevent sudden boiling".
 * analogWrite() on the Arduino-ESP32 core emits roughly 1 kHz PWM. A
 * mechanical relay's armature takes 5-10 ms to move, so at 1 kHz it does not
 * switch at all: it buzzes, its contacts chatter and arc, and the heater sits
 * in an undefined state somewhere between on and off. Relays die this way,
 * sometimes welded closed with the heater underneath them.
 *
 * A relay is switched by time proportioning instead: a slow window (seconds),
 * within which the relay is on for duty x window and off for the rest, with a
 * minimum dwell in each state so a duty near 0 or 1 cannot produce a
 * machine-gun of short pulses. A solid-state relay would let the window
 * shrink; a mechanical one wants it long.
 */
#define SF_RELAY_WINDOW_MS 2000u
#define SF_RELAY_MIN_DWELL_MS 200u

typedef struct {
    uint32_t window_ms;
    uint32_t min_dwell_ms;
    uint32_t window_start_ms;
    uint32_t last_change_ms;
    bool on;
    bool started;
} sf_relay_t;

static inline void sf_relay_init(sf_relay_t *r, uint32_t window_ms,
                                 uint32_t min_dwell_ms)
{
    r->window_ms = window_ms ? window_ms : SF_RELAY_WINDOW_MS;
    r->min_dwell_ms = min_dwell_ms;
    r->window_start_ms = 0u;
    r->last_change_ms = 0u;
    r->on = false;
    r->started = false;
}

/* `duty` is 0.0-1.0. Returns the state the relay should now be in.
 * `now_ms` is millis(); the subtractions are written so that the 49-day
 * wraparound is harmless. */
static inline bool sf_relay_update(sf_relay_t *r, float duty, uint32_t now_ms)
{
    uint32_t elapsed, on_ms;
    bool want;

    if (!r->started) {
        r->started = true;
        r->window_start_ms = now_ms;
        r->last_change_ms = now_ms;
    }

    if (duty < 0.0f) {
        duty = 0.0f;
    }
    if (duty > 1.0f) {
        duty = 1.0f;
    }

    elapsed = now_ms - r->window_start_ms;
    if (elapsed >= r->window_ms) {
        r->window_start_ms = now_ms;
        elapsed = 0u;
    }

    on_ms = (uint32_t)(duty * (float)r->window_ms);

    /* A duty too small to satisfy the minimum dwell is no heat at all, and a
     * duty too close to 1 for the off phase to satisfy it is full heat. Both
     * are safer than a pulse shorter than the armature can follow. */
    if (on_ms < r->min_dwell_ms) {
        want = false;
    } else if (r->window_ms - on_ms < r->min_dwell_ms) {
        want = true;
    } else {
        want = elapsed < on_ms;
    }

    if (want != r->on) {
        if (now_ms - r->last_change_ms < r->min_dwell_ms) {
            return r->on; /* hold: the armature has not settled */
        }
        r->on = want;
        r->last_change_ms = now_ms;
    }
    return r->on;
}

static inline void sf_relay_force_off(sf_relay_t *r, uint32_t now_ms)
{
    if (r->on) {
        r->last_change_ms = now_ms;
    }
    r->on = false;
}

/* ---------------------------------------------------------------------- */
/* MODULE IV (FIRE) — over-temperature interlock                           */
/* ---------------------------------------------------------------------- */

/* The previous firmware's only protection against a runaway heater was the
 * PID loop's own output. If the probe fell out of the vessel, DallasTemperature
 * returns -127 C, the `currentTemp > -100` guard skipped Compute() — and left
 * `heaterOutput` at whatever it last was, writing it to the relay forever. If
 * the gains were wrong, or the setpoint arrived over MQTT as 370 instead of
 * 37, nothing else said no.
 *
 * The interlock below is independent of the PID: it looks at the raw reading
 * and latches the heater off. It must be checked *before* the controller
 * runs, and its veto applied *after* it.
 *
 * ⚠️ This is not a safety device. A microcontroller that hangs, browns out or
 * is reflashed stops enforcing it, and the relay stays wherever it was. A
 * fermenter with a heater in it needs a thermal cutout — a bimetallic
 * thermostat or thermal fuse — wired in series with the heater, chosen to open
 * below the vessel's rating and answerable to no firmware. Fit one.
 */
#define SF_TEMP_SETPOINT_C 37.0f
/* C. autoethanogenum is done well below this; the number is set by what the
 * culture tolerates, not by what the vessel survives. */
#define SF_TEMP_CUTOFF_C 45.0f
/* A DS18B20 reads -55..125 C; anything outside is a fault, not a temperature.
 * -127 is DallasTemperature's DEVICE_DISCONNECTED_C. */
#define SF_TEMP_SENSOR_MIN_C (-55.0f)
#define SF_TEMP_SENSOR_MAX_C 125.0f
/* No fresh reading for this long and the heater goes off: a stale reading is
 * not a safe one. */
#define SF_TEMP_STALE_MS 5000u

typedef enum {
    SF_TEMP_OK = 0,
    SF_TEMP_FAULT_RANGE,  /* probe disconnected or reading nonsense */
    SF_TEMP_FAULT_STALE,  /* no successful conversion recently */
    SF_TEMP_FAULT_OVER    /* above the hard cutoff */
} sf_temp_fault_t;

typedef struct {
    bool tripped;          /* latched */
    sf_temp_fault_t reason;
    uint32_t tripped_at_ms;
    uint32_t last_good_ms;
    bool seen_reading;
} sf_interlock_t;

static inline void sf_interlock_init(sf_interlock_t *lk)
{
    lk->tripped = false;
    lk->reason = SF_TEMP_OK;
    lk->tripped_at_ms = 0u;
    lk->last_good_ms = 0u;
    lk->seen_reading = false;
}

static inline bool sf_temperature_in_range(float c)
{
    /* NaN fails both comparisons, which is the intended answer. */
    return c >= SF_TEMP_SENSOR_MIN_C && c <= SF_TEMP_SENSOR_MAX_C;
}

/* Feed every reading in. `reading_ok` is false when the driver itself failed.
 * Returns true when the heater may be energised. Once it returns false it
 * keeps returning false until sf_interlock_reset() is called by a human. */
static inline bool sf_interlock_update(sf_interlock_t *lk, float temp_c,
                                       bool reading_ok, uint32_t now_ms)
{
    if (!lk->seen_reading) {
        lk->seen_reading = true;
        lk->last_good_ms = now_ms;
    }

    if (!reading_ok || !sf_temperature_in_range(temp_c)) {
        if (now_ms - lk->last_good_ms >= SF_TEMP_STALE_MS) {
            if (!lk->tripped) {
                lk->tripped = true;
                lk->reason = reading_ok ? SF_TEMP_FAULT_STALE
                                        : SF_TEMP_FAULT_RANGE;
                lk->tripped_at_ms = now_ms;
            }
        }
        /* A single dropped conversion is not a fault, but it is not a licence
         * to heat either: hold the heater off until a good reading returns. */
        return false;
    }

    lk->last_good_ms = now_ms;

    if (temp_c >= SF_TEMP_CUTOFF_C && !lk->tripped) {
        lk->tripped = true;
        lk->reason = SF_TEMP_FAULT_OVER;
        lk->tripped_at_ms = now_ms;
    }

    return !lk->tripped;
}

/* Deliberately manual: an over-temperature event means something is wrong
 * with the vessel, the probe or the setpoint, and clearing it automatically
 * once the liquid cools would just start the cycle again. */
static inline void sf_interlock_reset(sf_interlock_t *lk, uint32_t now_ms)
{
    lk->tripped = false;
    lk->reason = SF_TEMP_OK;
    lk->tripped_at_ms = 0u;
    lk->last_good_ms = now_ms;
}

static inline const char *sf_temp_fault_name(sf_temp_fault_t f)
{
    switch (f) {
    case SF_TEMP_OK:
        return "OK";
    case SF_TEMP_FAULT_RANGE:
        return "SENSOR_OUT_OF_RANGE";
    case SF_TEMP_FAULT_STALE:
        return "SENSOR_STALE";
    case SF_TEMP_FAULT_OVER:
        return "OVER_TEMPERATURE";
    }
    return "UNKNOWN";
}

/* A setpoint arriving over MQTT is not trusted either. */
static inline bool sf_temp_setpoint_is_valid(float c)
{
    return c >= 15.0f && c <= SF_TEMP_CUTOFF_C - 2.0f;
}

static inline bool sf_ph_setpoint_is_valid(float ph)
{
    return ph >= 4.0f && ph <= 8.0f;
}

/* ---------------------------------------------------------------------- */
/* MODULE IV (FIRE) — dosing pump rate limit                               */
/* ---------------------------------------------------------------------- */

/* Dosing acid or base into a stirred vessel takes tens of seconds to show up
 * at the probe. A controller that keeps dosing while it waits will overshoot
 * every time, whatever its gains are. Doses are therefore fixed-length and
 * separated by a mixing dwell. */
#define SF_DOSE_MS 500u
#define SF_DOSE_DWELL_MS 30000u

typedef struct {
    uint32_t last_dose_end_ms;
    uint32_t dose_started_ms;
    bool dosing;
    bool started;
} sf_doser_t;

static inline void sf_doser_init(sf_doser_t *d)
{
    d->last_dose_end_ms = 0u;
    d->dose_started_ms = 0u;
    d->dosing = false;
    d->started = false;
}

/* Returns true while a dose should be flowing. `want_dose` is the
 * controller's request; it is honoured at most once per dwell. */
static inline bool sf_doser_update(sf_doser_t *d, bool want_dose,
                                   uint32_t now_ms)
{
    if (!d->started) {
        d->started = true;
        /* Allow the first dose immediately rather than after a dwell. */
        d->last_dose_end_ms = now_ms - SF_DOSE_DWELL_MS;
    }

    if (d->dosing) {
        if (now_ms - d->dose_started_ms >= SF_DOSE_MS) {
            d->dosing = false;
            d->last_dose_end_ms = now_ms;
        }
        return d->dosing;
    }

    if (want_dose && now_ms - d->last_dose_end_ms >= SF_DOSE_DWELL_MS) {
        d->dosing = true;
        d->dose_started_ms = now_ms;
        return true;
    }
    return false;
}

#endif /* SF_CONTROL_LOGIC_H */
