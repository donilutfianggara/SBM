#include <ESP8266WiFi.h>
#include <WiFiUDP.h>
#include <Wire.h>
#include <Adafruit_MPU6050.h>
#include <Adafruit_Sensor.h>

const char* ssid = "Dolly";
const char* password = "1114100102";

const int localPort = 4211;

WiFiUDP udp;
Adafruit_MPU6050 mpu;
char incomingBuffer[256];

void connectWiFi() {
  WiFi.begin(ssid, password);
  Serial.print("Connecting");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nConnected! IP: " + WiFi.localIP().toString());
}

void setup() {
  Serial.begin(115200);
  Wire.begin();
  if (!mpu.begin()) {
    Serial.println("MPU6050 not found!");
    while (1);
  }
  mpu.setAccelerometerRange(MPU6050_RANGE_2_G);
  mpu.setGyroRange(MPU6050_RANGE_250_DEG);
  mpu.setFilterBandwidth(MPU6050_BAND_21_HZ);

  connectWiFi();
  udp.begin(localPort);
  Serial.println("Ready, waiting for command...");
}

void loop() {
  int packetSize = udp.parsePacket();

  if (packetSize) {
    int len = udp.read(incomingBuffer, sizeof(incomingBuffer) - 1);
    incomingBuffer[len] = '\0';
    String command = String(incomingBuffer);

    IPAddress fromIP = udp.remoteIP();
    int fromPort = udp.remotePort();

    if (command == "START") {
      Serial.println("Streaming for 5 seconds...");

      unsigned long startTime = millis();
      unsigned long elapsed = 0;

      while (elapsed < 5000) {
        sensors_event_t accel, gyro, temp;
        mpu.getEvent(&accel, &gyro, &temp);

        float ax = accel.acceleration.x;
        elapsed = millis() - startTime;

        // Format: timestamp,ax
        String message = String(elapsed) + "," + String(ax, 4);

        udp.beginPacket(fromIP, fromPort);
        udp.print(message);
        udp.endPacket();

        Serial.println("Sent: " + message);
        delay(50);  // 20 samples per second
      }

      // Send END signal
      udp.beginPacket(fromIP, fromPort);
      udp.print("END");
      udp.endPacket();
      Serial.println("Stream finished!");

    } else if (command == "PING") {
      udp.beginPacket(fromIP, fromPort);
      udp.print("PONG");
      udp.endPacket();
    }
  }
}