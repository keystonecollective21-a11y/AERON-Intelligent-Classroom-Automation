# Aeron ESP32 firmware (sensor-free classroom control)

This firmware controls the existing fan and two lights through MQTT. It publishes device connectivity and ESP32 telemetry. It does not use temperature, humidity, PIR, LDR, occupancy, weather or other environmental sensors.

## Pins
- Fan relay: GPIO 26
- Light 1 relay: GPIO 27
- Light 2 relay: GPIO 25
- Existing optional PZEM-004T energy meter UART: RX 16, TX 17 (disabled by default)

## Build
1. Install Arduino IDE and ESP32 board support.
2. Install PubSubClient. If using the already-supported PZEM energy meter, install PZEM004Tv30 and set `ENABLE_PZEM` to `1`.
3. Copy `secrets.example.h` to `secrets.h`, fill Wi-Fi and MQTT credentials and a valid MQTT root CA.
4. Select the correct ESP32 board and upload.

The PZEM is only for existing energy measurements needed by the energy analytics module; it is not an environmental sensor. Use isolated, correctly rated hardware and a qualified electrician for mains wiring.

## Local hardware upgrade
Install LiquidCrystal_I2C in addition to PubSubClient. Switches GPIO 18/19/23 connect to GND when ON; LCD SDA 21, SCL 22, address 0x27. Physical switch changes override dashboard commands; LCD shows commanded relay states. Startup follows physical switch positions. MQTT retries can briefly delay switch handling. The supplied secrets.h is private local-test configuration, not for customer distribution. Verify 192.168.56.1 is reachable from ESP32 (often a virtual adapter). Backend .env must use the same broker and prefix, port 1883 and MQTT_TLS=false, with valid backend credentials. For TLS use secrets.example.h with valid CA and credentials. Never expose port 1883 publicly. Compile and test with mains disconnected; physical acceptance is pending.
