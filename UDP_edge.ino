#include <ESP8266WiFi.h>
#include <WiFiUDP.h>
#include <Wire.h>
#include <Adafruit_MPU6050.h>
#include <Adafruit_Sensor.h>

const char* ssid     = "Dolly";
const char* password = "1114100102";

const int localPort = 4211;

WiFiUDP udp;
Adafruit_MPU6050 mpu;
char incomingBuffer[256];

// ─── Particle Filter Config ───────────────────────────────
#define NUM_PARTICLES  500
#define PROCESS_NOISE  0.1f
#define MEASURE_NOISE  0.5f

float particles[NUM_PARTICLES];
float weights[NUM_PARTICLES];

// ─── Particle Filter Functions ────────────────────────────
void initParticles(float initialValue) {
  for (int i = 0; i < NUM_PARTICLES; i++) {
    float u1    = (float)random(1, 10000) / 10000.0f;
    float u2    = (float)random(1, 10000) / 10000.0f;
    float randN = sqrt(-2.0f * log(u1)) * cos(2.0f * PI * u2);
    particles[i] = initialValue + PROCESS_NOISE * randN;
    weights[i]   = 1.0f / NUM_PARTICLES;
  }
}

void predict() {
  for (int i = 0; i < NUM_PARTICLES; i++) {
    float u1    = (float)random(1, 10000) / 10000.0f;
    float u2    = (float)random(1, 10000) / 10000.0f;
    float randN = sqrt(-2.0f * log(u1)) * cos(2.0f * PI * u2);
    particles[i] += PROCESS_NOISE * randN;
  }
}

void updateWeights(float measurement) {
  float sumW = 0.0f;
  for (int i = 0; i < NUM_PARTICLES; i++) {
    float diff  = particles[i] - measurement;
    weights[i] *= exp(-0.5f * (diff * diff) / (MEASURE_NOISE * MEASURE_NOISE));
    weights[i] += 1e-10f;
    sumW        += weights[i];
  }
  for (int i = 0; i < NUM_PARTICLES; i++) {
    weights[i] /= sumW;
  }
}

float effectiveParticles() {
  float sumSq = 0.0f;
  for (int i = 0; i < NUM_PARTICLES; i++) {
    sumSq += weights[i] * weights[i];
  }
  return 1.0f / sumSq;
}

void resample() {
  static float tempParticles[NUM_PARTICLES];
  float cumulative[NUM_PARTICLES];

  cumulative[0] = weights[0];
  for (int i = 1; i < NUM_PARTICLES; i++) {
    cumulative[i] = cumulative[i - 1] + weights[i];
  }

  float step  = 1.0f / NUM_PARTICLES;
  float start = (float)random(0, 10000) / 10000.0f * step;
  int   idx   = 0;

  for (int i = 0; i < NUM_PARTICLES; i++) {
    float target = start + i * step;
    while (idx < NUM_PARTICLES - 1 && cumulative[idx] < target) {
      idx++;
    }
    tempParticles[i] = particles[idx];
  }

  for (int i = 0; i < NUM_PARTICLES; i++) {
    particles[i] = tempParticles[i];
    weights[i]   = 1.0f / NUM_PARTICLES;
  }
}

float getEstimate() {
  float estimate = 0.0f;
  for (int i = 0; i < NUM_PARTICLES; i++) {
    estimate += particles[i] * weights[i];
  }
  return estimate;
}

// ─── WiFi ─────────────────────────────────────────────────
void connectWiFi() {
  WiFi.begin(ssid, password);
  Serial.print("Connecting");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nConnected! IP: " + WiFi.localIP().toString());
}

// ─── Setup ────────────────────────────────────────────────
void setup() {
  Serial.begin(115200);
  randomSeed(analogRead(A0));

  Serial.println("Free heap: " + String(ESP.getFreeHeap()) + " bytes");

  Wire.begin();
  if (!mpu.begin()) {
    Serial.println("MPU6050 not found!");
    while (1);
  }
  mpu.setAccelerometerRange(MPU6050_RANGE_2_G);
  mpu.setGyroRange(MPU6050_RANGE_250_DEG);
  mpu.setFilterBandwidth(MPU6050_BAND_21_HZ);
  Serial.println("MPU6050 ready!");

  connectWiFi();
  udp.begin(localPort);

  Serial.println("Free heap after init: " + String(ESP.getFreeHeap()) + " bytes");
  Serial.println("Ready, waiting for START command...");
}

// ─── Loop ─────────────────────────────────────────────────
void loop() {
  int packetSize = udp.parsePacket();

  if (packetSize) {
    int len = udp.read(incomingBuffer, sizeof(incomingBuffer) - 1);
    incomingBuffer[len] = '\0';
    String command = String(incomingBuffer);

    IPAddress fromIP   = udp.remoteIP();
    int       fromPort = udp.remotePort();

    if (command == "START") {
      Serial.println("Starting collection + filtering (X axis only)...");

      sensors_event_t accel, gyro, temp;
      mpu.getEvent(&accel, &gyro, &temp);
      initParticles(accel.acceleration.x);  // ✅ init with X only

      unsigned long startTime       = millis();
      unsigned long elapsed         = 0;
      unsigned long total_filter_us = 0;

      while (elapsed < 5000) {
        mpu.getEvent(&accel, &gyro, &temp);

        float ax_raw = accel.acceleration.x;  // ✅ X axis only
        // ay and az ignored
        elapsed = millis() - startTime;

        // ── Particle Filter (X only) ──
        unsigned long t_filter_start = micros();

        predict();
        updateWeights(ax_raw);
        if (effectiveParticles() < NUM_PARTICLES / 2.0f) {
          resample();
        }
        float ax_filtered = getEstimate();

        unsigned long proc_us = micros() - t_filter_start;
        total_filter_us      += proc_us;

        // Format: timestamp,raw_x,filtered_x,proc_us,total_elapsed_us
        String message = String(elapsed)           + ","
                       + String(ax_raw,      4)    + ","
                       + String(ax_filtered, 4)    + ","
                       + String(proc_us)           + ","
                       + String(total_filter_us);

        udp.beginPacket(fromIP, fromPort);
        udp.print(message);
        udp.endPacket();

        Serial.println(message);
        delay(50);
      }

      // Send END
      udp.beginPacket(fromIP, fromPort);
      udp.print("END");
      udp.endPacket();
      Serial.println("Done! Free heap: " + String(ESP.getFreeHeap()) + " bytes");

    } else if (command == "PING") {
      udp.beginPacket(fromIP, fromPort);
      udp.print("PONG");
      udp.endPacket();
    }
  }
}