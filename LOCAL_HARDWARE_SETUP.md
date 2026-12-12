# AERON local hardware setup

This package preserves the uploaded backend, frontend, migrations and simulator. It is based on the uploaded archive, not a newer local Git checkout.

1. Follow README.md for PostgreSQL and backend/frontend installation. Copy backend/.env.example to backend/.env if needed and configure database, admin and JWT settings.
2. Set backend MQTT_HOST to the reachable broker address (127.0.0.1 if running on the same Windows host), MQTT_PORT=1883, MQTT_TLS=false, MQTT_TOPIC_PREFIX=classroom, and valid backend MQTT credentials. Do not overwrite existing database credentials.
3. Verify broker listener, firewall and ACLs; ESP32 must reach 192.168.56.1 on Aeron Wi-Fi. If this is a virtual adapter, change firmware secrets.h to the actual Wi-Fi IPv4.
4. Open firmware/aeron_esp32/aeron_esp32.ino in Arduino IDE. Install ESP32 core, PubSubClient and LiquidCrystal_I2C. Select actual board and COM port. Verify, then upload with mains disconnected.
5. Test local switches, LCD and dashboard controls. Commands: classroom/fan1, classroom/light1, classroom/light2 with ON/OFF; states append /state. Status classroom/status; telemetry classroom/telemetry.
6. Rotate passwords and remove secrets.h before distributing. Use TLS for production.

Firmware was not compiled or flashed in this environment. Existing optional PZEM remains disabled. No environmental sensors added.
