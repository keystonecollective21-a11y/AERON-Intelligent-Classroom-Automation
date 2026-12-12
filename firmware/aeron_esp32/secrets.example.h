#pragma once
#define WIFI_SSID "YOUR_WIFI_NAME"
#define WIFI_PASSWORD "YOUR_WIFI_PASSWORD"
#define MQTT_HOST "YOUR_MQTT_BROKER_HOST"
#define MQTT_PORT 8883
#define MQTT_USER "aeron-esp32"
#define MQTT_PASSWORD "YOUR_MQTT_PASSWORD"
// Paste your broker's trusted root CA certificate here. Do not use setInsecure() in production.
static const char MQTT_ROOT_CA[] PROGMEM = R"CERT(
-----BEGIN CERTIFICATE-----
PASTE_BROKER_ROOT_CA_HERE
-----END CERTIFICATE-----
)CERT";
