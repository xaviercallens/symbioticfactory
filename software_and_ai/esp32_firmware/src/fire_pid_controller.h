#ifndef FIRE_PID_CONTROLLER_H
#define FIRE_PID_CONTROLLER_H

#include <Arduino.h>
#include <DallasTemperature.h>
#include <OneWire.h>
#include <PID_v1.h>
#include <Preferences.h>

#include "control_logic.h"

// MODULE IV (FIRE) - Clostridium Fermentation Control
//
// ⚠️ NOT TESTED ON HARDWARE. The logic in control_logic.h is covered by
// host-compiled unit tests; nothing in this file has been run on an ESP32, a
// relay, a probe or a fermenter.
//
// ⚠️ FIT A THERMAL CUTOUT. The over-temperature interlock below is firmware.
// A microcontroller that hangs, browns out or is being reflashed stops
// enforcing it and leaves the relay wherever it was. A bimetallic thermostat
// or thermal fuse in series with the heater, opening below the vessel's
// rating, is the actual protection; this code is the convenience on top of it.

#define TEMP_WIRE_BUS 15
#define PH_SENSOR_PIN 34
#define HEATER_RELAY_PIN 18
#define ACID_PUMP_PIN 19
#define BASE_PUMP_PIN 21

// --- Temperature Control ---
OneWire oneWire(TEMP_WIRE_BUS);
DallasTemperature sensors(&oneWire);

double tempSetpoint = SF_TEMP_SETPOINT_C; // 37 C for C. autoethanogenum
double currentTemp = 0;
double heaterDuty = 0; // 0.0 - 1.0, NOT a PWM byte

// Conservative PID tuning for thermal mass.
// NOTE: these gains are inherited, not tuned. They have never been run against
// a real vessel, and the interlock below exists partly because of that.
double Kp_t = 2.0, Ki_t = 0.5, Kd_t = 0.1;
PID tempPID(&currentTemp, &heaterDuty, &tempSetpoint, Kp_t, Ki_t, Kd_t,
            DIRECT);

// FIXED: the heater used to be driven with
//
//     analogWrite(HEATER_RELAY_PIN, heaterOutput);   // 0-255, ~1 kHz PWM
//
// into a mechanical relay, under a comment reading "Limit relay PWM to prevent
// sudden boiling". A relay armature takes 5-10 ms to move; at 1 kHz it cannot
// switch at all. It buzzes, the contacts chatter and arc, and the heater ends
// up in an undefined state. Relays fail welded closed this way. The relay is
// now time-proportioned over a 2 s window with a 200 ms minimum dwell.
sf_relay_t heaterRelay;

// FIXED: the only thing between the fermenter and a runaway heater was the PID
// loop's own output. If the probe dropped out, DallasTemperature returned
// -127 C, the `currentTemp > -100` guard skipped Compute(), and the last
// heaterOutput stayed on the relay indefinitely.
sf_interlock_t thermalInterlock;
unsigned long lastInterlockReportMs = 0;

// --- pH Control ---
// Target 5.8 (ethanol) or 6.4 (acetate/butanol); see the WETWARE note in the
// digital twin about how little evidence there is for either number.
double phSetpoint = 5.8;
double currentPh = -1.0; // negative until the probe is calibrated
int phCounts = 0;

double Kp_ph = 1.0, Ki_ph = 0.2, Kd_ph = 0.05;
double phOutput = 0; // negative: needs acid. positive: needs base.
PID phPID(&currentPh, &phOutput, &phSetpoint, Kp_ph, Ki_ph, Kd_ph, DIRECT);

// FIXED: pH was read as map(analogRead(pin), 0, 4095, 0, 140) / 10.0 — an
// invented straight line asserting that 0 counts is pH 0 and full scale is
// pH 14. No glass electrode behaves like that, and the firmware dosed acid and
// base from it. Two buffers (4.01 and 6.86) are now required before either
// pump can run, and the calibration survives a reboot in NVS.
sf_ph_calibration_t phCalibration;
Preferences phPrefs;

// Dosing is rate-limited: acid or base takes tens of seconds to reach the
// probe, so a controller that keeps pumping while it waits always overshoots.
sf_doser_t acidDoser;
sf_doser_t baseDoser;

#define PH_DEADBAND 0.15

static void loadPhCalibration() {
    sf_ph_calibration_clear(&phCalibration);
    phPrefs.begin("sf-ph", true);
    if (phPrefs.getBool("have", false)) {
        phCalibration.counts_low = phPrefs.getInt("cl", 0);
        phCalibration.counts_high = phPrefs.getInt("ch", 0);
        phCalibration.ph_low = phPrefs.getFloat("pl", SF_PH_BUFFER_LOW);
        phCalibration.ph_high = phPrefs.getFloat("ph", SF_PH_BUFFER_HIGH);
        phCalibration.have_low = true;
        phCalibration.have_high = true;
    }
    phPrefs.end();

    if (sf_ph_calibration_is_valid(&phCalibration)) {
        Serial.printf("[FIRE] pH calibration loaded: %.2f@%ld, %.2f@%ld "
                      "(%.1f counts/pH)\n",
                      phCalibration.ph_low, (long)phCalibration.counts_low,
                      phCalibration.ph_high, (long)phCalibration.counts_high,
                      sf_ph_counts_per_unit(&phCalibration));
    } else {
        Serial.println("[FIRE] pH probe is NOT CALIBRATED. Dosing pumps are "
                       "disabled. Calibrate with: CAL LOW / CAL HIGH");
    }
}

static void savePhCalibration() {
    phPrefs.begin("sf-ph", false);
    phPrefs.putBool("have",
                    phCalibration.have_low && phCalibration.have_high);
    phPrefs.putInt("cl", phCalibration.counts_low);
    phPrefs.putInt("ch", phCalibration.counts_high);
    phPrefs.putFloat("pl", phCalibration.ph_low);
    phPrefs.putFloat("ph", phCalibration.ph_high);
    phPrefs.end();
}

static int readPhCountsAveraged() {
    long sum = 0;
    for (int i = 0; i < 32; i++) {
        sum += analogRead(PH_SENSOR_PIN);
        delay(2);
    }
    return (int)(sum / 32);
}

// Serial/MQTT hook: put the probe in a buffer, let it settle, then call this.
void calibratePhPoint(bool isLowBuffer, float bufferPh) {
    int counts = readPhCountsAveraged();
    if (isLowBuffer) {
        phCalibration.counts_low = counts;
        phCalibration.ph_low = bufferPh;
        phCalibration.have_low = true;
    } else {
        phCalibration.counts_high = counts;
        phCalibration.ph_high = bufferPh;
        phCalibration.have_high = true;
    }
    Serial.printf("[FIRE] Calibration point recorded: pH %.2f = %d counts\n",
                  bufferPh, counts);

    if (phCalibration.have_low && phCalibration.have_high) {
        if (sf_ph_calibration_is_valid(&phCalibration)) {
            savePhCalibration();
            Serial.printf("[FIRE] pH CALIBRATED: %.1f counts/pH. Dosing "
                          "enabled.\n",
                          sf_ph_counts_per_unit(&phCalibration));
        } else {
            Serial.printf("[FIRE] CALIBRATION REJECTED: %.1f counts/pH is "
                          "outside %.0f-%.0f. Check the probe, the board gain "
                          "and the buffers. Dosing stays disabled.\n",
                          sf_ph_counts_per_unit(&phCalibration),
                          SF_PH_MIN_COUNTS_PER_UNIT,
                          SF_PH_MAX_COUNTS_PER_UNIT);
        }
    }
}

void clearPhCalibration() {
    sf_ph_calibration_clear(&phCalibration);
    savePhCalibration();
    Serial.println("[FIRE] pH calibration cleared. Dosing disabled.");
}

bool phIsCalibrated() { return sf_ph_calibration_is_valid(&phCalibration); }

bool thermalInterlockTripped() { return thermalInterlock.tripped; }

const char *thermalInterlockReason() {
    return sf_temp_fault_name(thermalInterlock.reason);
}

void resetThermalInterlock() {
    Serial.printf("[FIRE] Thermal interlock reset (was %s). Check the vessel "
                  "and the probe before trusting this.\n",
                  sf_temp_fault_name(thermalInterlock.reason));
    sf_interlock_reset(&thermalInterlock, millis());
}

void initFIREControllers() {
  sensors.begin();
  sensors.setResolution(12);

  pinMode(HEATER_RELAY_PIN, OUTPUT);
  pinMode(ACID_PUMP_PIN, OUTPUT);
  pinMode(BASE_PUMP_PIN, OUTPUT);

  // Safety off
  digitalWrite(HEATER_RELAY_PIN, LOW);
  digitalWrite(ACID_PUMP_PIN, LOW);
  digitalWrite(BASE_PUMP_PIN, LOW);

  sf_relay_init(&heaterRelay, SF_RELAY_WINDOW_MS, SF_RELAY_MIN_DWELL_MS);
  sf_interlock_init(&thermalInterlock);
  sf_doser_init(&acidDoser);
  sf_doser_init(&baseDoser);

  tempPID.SetMode(AUTOMATIC);
  // The output is a DUTY FRACTION for the time-proportioned relay, not a PWM
  // byte. SetSampleTime matches the relay window: computing faster than the
  // relay can act only adds noise.
  tempPID.SetOutputLimits(0.0, 1.0);
  tempPID.SetSampleTime((int)SF_RELAY_WINDOW_MS);

  phPID.SetMode(AUTOMATIC);
  phPID.SetOutputLimits(-1.0, 1.0);
  phPID.SetSampleTime(1000);

  analogReadResolution(12);
  loadPhCalibration();

  Serial.println("[FIRE] Fermentation controllers initialized.");
  Serial.printf("[FIRE] Hard over-temperature cutoff: %.1f C (latching, "
                "independent of the PID).\n",
                SF_TEMP_CUTOFF_C);
}

void processFIREControllers() {
  unsigned long now = millis();

  // ------------------------------------------------------------------
  // 1. Temperature: interlock FIRST, then the controller, then the veto.
  // ------------------------------------------------------------------
  sensors.requestTemperatures();
  float reading = sensors.getTempCByIndex(0);
  bool readingOk = (reading != DEVICE_DISCONNECTED_C);

  bool heatingPermitted =
      sf_interlock_update(&thermalInterlock, reading, readingOk, now);

  if (readingOk && sf_temperature_in_range(reading)) {
    currentTemp = reading;
  }

  if (!sf_temp_setpoint_is_valid((float)tempSetpoint)) {
    // Defensive: a bad setpoint should never have been stored, but if one is
    // there, do not heat towards it.
    heatingPermitted = false;
  }

  bool heaterOn = false;
  if (heatingPermitted) {
    tempPID.Compute();
    heaterOn = sf_relay_update(&heaterRelay, (float)heaterDuty, now);
  } else {
    // The veto is applied to the pin directly, not by asking the PID nicely.
    tempPID.SetMode(MANUAL);
    heaterDuty = 0;
    tempPID.SetMode(AUTOMATIC);
    sf_relay_force_off(&heaterRelay, now);
    heaterOn = false;

    if (now - lastInterlockReportMs >= 5000UL) {
      lastInterlockReportMs = now;
      Serial.printf("[FIRE] HEATER LOCKED OFF — %s (last reading %.2f C)%s\n",
                    sf_temp_fault_name(thermalInterlock.reason), reading,
                    thermalInterlock.tripped ? " [LATCHED: send RESET]" : "");
    }
  }
  digitalWrite(HEATER_RELAY_PIN, heaterOn ? HIGH : LOW);

  // ------------------------------------------------------------------
  // 2. pH: no calibration, no dosing.
  // ------------------------------------------------------------------
  phCounts = analogRead(PH_SENSOR_PIN);
  currentPh = sf_ph_from_counts(&phCalibration, phCounts);

  if (!phIsCalibrated()) {
    digitalWrite(ACID_PUMP_PIN, LOW);
    digitalWrite(BASE_PUMP_PIN, LOW);
    return;
  }

  phPID.Compute();

  bool wantBase = phOutput > PH_DEADBAND;
  bool wantAcid = phOutput < -PH_DEADBAND;

  // Never both, whatever the controller says.
  bool baseOn = sf_doser_update(&baseDoser, wantBase && !wantAcid, now);
  bool acidOn = sf_doser_update(&acidDoser, wantAcid && !wantBase, now);
  if (baseOn && acidOn) {
    baseOn = acidOn = false;
  }

  // Pumps are switched, not PWM-ed: dose length does the metering.
  digitalWrite(BASE_PUMP_PIN, baseOn ? HIGH : LOW);
  digitalWrite(ACID_PUMP_PIN, acidOn ? HIGH : LOW);
}

// AI hook to dynamically shift metabolism (e.g. from ethanol to acetate).
// Returns false when the request was rejected.
bool updatePhSetpoint(double newPh) {
  if (!sf_ph_setpoint_is_valid((float)newPh)) {
    Serial.printf("[FIRE] REJECTED pH setpoint %.2f (allowed 4.0-8.0)\n",
                  newPh);
    return false;
  }
  phSetpoint = newPh;
  Serial.printf("[FIRE] Target pH shifted to %.2f\n", phSetpoint);
  return true;
}

// Same guard for the temperature setpoint, which previously had none at all.
bool updateTempSetpoint(double newTemp) {
  if (!sf_temp_setpoint_is_valid((float)newTemp)) {
    Serial.printf("[FIRE] REJECTED temperature setpoint %.2f C (allowed "
                  "15.0-%.1f C)\n",
                  newTemp, SF_TEMP_CUTOFF_C - 2.0f);
    return false;
  }
  tempSetpoint = newTemp;
  Serial.printf("[FIRE] Target temperature set to %.2f C\n", tempSetpoint);
  return true;
}

#endif // FIRE_PID_CONTROLLER_H
