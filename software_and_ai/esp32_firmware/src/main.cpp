/*
 * Symbiotic Factory — ESP32 edge control node (OS-WEFC v1.0)
 *
 * ⚠️ NOT TESTED ON HARDWARE. None of this firmware has been run on an ESP32,
 * a relay, a probe, a pump or a fermenter. The control logic in
 * control_logic.h is covered by host-compiled unit tests
 * (test/test_control_logic.c) and that is the whole of the verification.
 * Before the heater is energised for the first time, read the safety notes in
 * fire_pid_controller.h — in particular, fit a thermal cutout in series with
 * the heater. Firmware is not a safety device.
 */

#include <Arduino.h>
#include <PubSubClient.h>
#include <WiFi.h>

#include "fire_pid_controller.h"
#include "water_led_pulsing.h"

// --- Telemetry Configuration ---
// Replace these before flashing. They are placeholders, not credentials; keep
// real ones out of version control (an untracked secrets.h, or NVS).
const char *ssid = "YOUR_WIFI_SSID";
const char *password = "YOUR_WIFI_PASSWORD";
const char *mqtt_server = "192.168.1.100"; // Local Edge AI Server

WiFiClient espClient;
PubSubClient client(espClient);

unsigned long lastTelemetryTime = 0;
const long telemetryInterval = 5000; // Publish every 5 seconds

void setup_wifi() {
  delay(10);
  Serial.println();
  Serial.print("Connecting to ");
  Serial.println(ssid);

  WiFi.begin(ssid, password);

  // Default to offline mode if Wi-Fi fails to allow local PID loops to continue
  int retries = 0;
  while (WiFi.status() != WL_CONNECTED && retries < 20) {
    delay(500);
    Serial.print(".");
    retries++;
  }
  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("\nWiFi connected");
  } else {
    Serial.println("\nWiFi failed. Operating offline.");
  }
}

void mqttCallback(char *topic, byte *payload, unsigned int length) {
  String message;
  for (unsigned int i = 0; i < length; i++)
    message += (char)payload[i];

  String t(topic);

  // Edge AI commands route here. Every setpoint is range-checked before it is
  // accepted: an MQTT broker is not a trusted source of a heater setpoint.
  if (t == "symbiotic/water/set_hz") {
    updatePulseFrequency(message.toFloat());
  } else if (t == "symbiotic/fire/set_ph") {
    updatePhSetpoint(message.toDouble());
  } else if (t == "symbiotic/fire/set_temp") {
    updateTempSetpoint(message.toDouble());
  } else if (t == "symbiotic/fire/reset_interlock") {
    // Deliberately explicit: clearing a latched over-temperature trip is an
    // operator decision, never automatic.
    if (message == "CONFIRM") {
      resetThermalInterlock();
    } else {
      Serial.println("[FIRE] Interlock reset ignored: payload must be CONFIRM");
    }
  }
}

void reconnect() {
  if (WiFi.status() == WL_CONNECTED && !client.connected()) {
    Serial.print("Attempting MQTT connection...");
    if (client.connect("SymbioticFactory_Node1")) {
      Serial.println("connected");
      client.subscribe("symbiotic/water/set_hz");
      client.subscribe("symbiotic/fire/set_ph");
      client.subscribe("symbiotic/fire/set_temp");
      client.subscribe("symbiotic/fire/reset_interlock");
    } else {
      Serial.print("failed, rc=");
      Serial.println(client.state());
    }
  }
}

// Serial console, so the probe can be calibrated with nothing but a USB cable:
//   CAL LOW    - probe is sitting in the pH 4.01 buffer
//   CAL HIGH   - probe is sitting in the pH 6.86 buffer
//   CAL CLEAR  - forget the calibration (disables dosing)
//   STATUS     - print the control state
//   RESET      - clear a latched thermal interlock
void processSerialCommands() {
  if (!Serial.available()) {
    return;
  }
  String line = Serial.readStringUntil('\n');
  line.trim();
  line.toUpperCase();

  if (line == "CAL LOW") {
    Serial.printf("[CAL] Reading pH %.2f buffer — hold still...\n",
                  SF_PH_BUFFER_LOW);
    calibratePhPoint(true, SF_PH_BUFFER_LOW);
  } else if (line == "CAL HIGH") {
    Serial.printf("[CAL] Reading pH %.2f buffer — hold still...\n",
                  SF_PH_BUFFER_HIGH);
    calibratePhPoint(false, SF_PH_BUFFER_HIGH);
  } else if (line == "CAL CLEAR") {
    clearPhCalibration();
  } else if (line == "RESET") {
    resetThermalInterlock();
  } else if (line == "STATUS") {
    Serial.printf("[STATUS] temp=%.2fC setpoint=%.2fC duty=%.2f heater=%s\n",
                  currentTemp, tempSetpoint, heaterDuty,
                  thermalInterlockTripped() ? "LOCKED OFF" : "under control");
    Serial.printf("[STATUS] interlock=%s\n", thermalInterlockReason());
    if (phIsCalibrated()) {
      Serial.printf("[STATUS] pH=%.2f setpoint=%.2f raw=%d (%.1f counts/pH)\n",
                    currentPh, phSetpoint, phCounts,
                    sf_ph_counts_per_unit(&phCalibration));
    } else {
      Serial.printf("[STATUS] pH NOT CALIBRATED, raw=%d, pumps disabled\n",
                    phCounts);
    }
    Serial.printf("[STATUS] LED %.2f Hz (half period %u us)\n",
                  currentPulseFrequencyHz, pulseHalfPeriodUs);
  } else if (line.length() > 0) {
    Serial.println("[CMD] CAL LOW | CAL HIGH | CAL CLEAR | RESET | STATUS");
  }
}

void setup() {
  Serial.begin(115200);
  Serial.println("--- Booting Symbiotic Factory Core (OS-WEFC v1.0) ---");
  Serial.println("--- NOT VALIDATED ON HARDWARE. Fit a thermal cutout. ---");

  initLEDPulsing();
  initFIREControllers();

  setup_wifi();
  client.setServer(mqtt_server, 1883);
  client.setCallback(mqttCallback);
}

void loop() {
  if (!client.connected() && WiFi.status() == WL_CONNECTED) {
    reconnect();
  }
  client.loop();
  processSerialCommands();

  // 1. Execute microsecond/millisecond real-time edge control
  processLEDPulsing();
  processFIREControllers();

  // 2. Publish telemetry to Edge AI
  unsigned long currentMillis = millis();
  if (currentMillis - lastTelemetryTime >= (unsigned long)telemetryInterval) {
    lastTelemetryTime = currentMillis;

    if (client.connected()) {
      char telemetryPayload[256];
      // Send FIRE module thermodynamic state. pH is published as null when the
      // probe is uncalibrated rather than as a fabricated number: the Edge AI
      // must not train or act on an invented reading.
      if (phIsCalibrated()) {
        snprintf(telemetryPayload, sizeof(telemetryPayload),
                 "{\"temp\":%.2f,\"ph\":%.2f,\"hz\":%.2f,\"duty\":%.3f,"
                 "\"interlock\":\"%s\",\"ph_calibrated\":true}",
                 currentTemp, currentPh, currentPulseFrequencyHz, heaterDuty,
                 thermalInterlockReason());
      } else {
        snprintf(telemetryPayload, sizeof(telemetryPayload),
                 "{\"temp\":%.2f,\"ph\":null,\"hz\":%.2f,\"duty\":%.3f,"
                 "\"interlock\":\"%s\",\"ph_calibrated\":false}",
                 currentTemp, currentPulseFrequencyHz, heaterDuty,
                 thermalInterlockReason());
      }
      client.publish("symbiotic/telemetry/state", telemetryPayload);
      Serial.printf("[TX] %s\n", telemetryPayload);
    }
  }
}
