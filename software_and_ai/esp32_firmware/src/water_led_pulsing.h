#ifndef WATER_LED_PULSING_H
#define WATER_LED_PULSING_H

#include <Arduino.h>
#include <Adafruit_NeoPixel.h>

#include "control_logic.h"

// MODULE II (WATER) - Flashing-Light Effect Configuration
#define LED_PIN         4
#define NUM_LEDS        60

// Instantiating the NeoPixel strip
Adafruit_NeoPixel strip(NUM_LEDS, LED_PIN, NEO_GRB + NEO_KHZ800);

// Default pulse frequency (Hz). Can be dynamically updated via MQTT from AI.
//
// FIXED: the strip used to run at HALF this frequency. The old code computed
//
//     pulseIntervalMs = 1000.0 / currentPulseFrequencyHz;   // 40 ms at 25 Hz
//
// and then toggled the strip every pulseIntervalMs. A light/dark cycle is two
// toggles, so the delivered frequency was 12.5 Hz, not 25 Hz — and the digital
// twin's flashing-light productivity numbers were quoted against the setpoint,
// not against what the hardware did. Storing the interval in an `unsigned long`
// truncated it as well: 1000/30 became 33 ms rather than 33.33.
//
// The half period is now held in microseconds, so the frequency that goes in is
// the frequency that comes out. See sf_led_half_period_us() and the tests in
// test/test_control_logic.c.
float currentPulseFrequencyHz = 25.0f;
uint32_t pulseHalfPeriodUs = 0;
unsigned long lastPulseMicros = 0;
bool ledsOn = false;

void initLEDPulsing() {
    strip.begin();
    strip.show(); // Initialize all pixels to 'off'
    pulseHalfPeriodUs = sf_led_half_period_us(currentPulseFrequencyHz);
    lastPulseMicros = micros();
    Serial.printf("[WATER] LED cycloreactor initialized at %.2f Hz "
                  "(half period %u us).\n",
                  currentPulseFrequencyHz, pulseHalfPeriodUs);
}

void processLEDPulsing() {
    unsigned long nowMicros = micros();

    // The flashing-light effect: rapid light/dark cycling to outrun
    // photoinhibition. One cycle = one ON phase + one OFF phase.
    if ((unsigned long)(nowMicros - lastPulseMicros) >= pulseHalfPeriodUs) {
        lastPulseMicros = nowMicros;
        ledsOn = !ledsOn;

        if (ledsOn) {
            // Pulse RED (680nm) and BLUE (450nm) optimized for Chlorophyll a/b
            strip.fill(strip.Color(255, 0, 100));
        } else {
            strip.clear();
        }
        // NOTE: writing NUM_LEDS pixels takes NUM_LEDS x 30 us with interrupts
        // disabled (1.8 ms for 60). That is why SF_LED_MAX_HZ is 100 Hz: above
        // it the write is a large fraction of the half period and the duty
        // cycle stops being 50%. It also blocks the FIRE control loop for that
        // long, which is acceptable for a thermal process and would not be for
        // anything faster.
        strip.show();
    }
}

// AI hook to update the flashing frequency dynamically based on OD sensors.
// Returns false when the request was rejected, so the caller can say so.
bool updatePulseFrequency(float newFreqHz) {
    if (!sf_led_frequency_is_valid(newFreqHz)) {
        Serial.printf("[WATER] REJECTED pulse frequency %.2f Hz "
                      "(allowed %.1f-%.1f Hz)\n",
                      newFreqHz, SF_LED_MIN_HZ, SF_LED_MAX_HZ);
        return false;
    }
    currentPulseFrequencyHz = newFreqHz;
    pulseHalfPeriodUs = sf_led_half_period_us(currentPulseFrequencyHz);
    Serial.printf("[WATER] LED pulse frequency set to %.2f Hz "
                  "(half period %u us, delivered %.2f Hz)\n",
                  currentPulseFrequencyHz, pulseHalfPeriodUs,
                  sf_led_actual_hz(pulseHalfPeriodUs));
    return true;
}

#endif // WATER_LED_PULSING_H
