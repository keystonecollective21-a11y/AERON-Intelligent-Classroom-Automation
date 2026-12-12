
import json
import logging
import time

import paho.mqtt.client as mqtt

BROKER = "127.0.0.1"
PORT = 1883
PREFIX = "classroom"

DEVICES = {
    "fan1": "OFF",
    "light1": "OFF",
    "light2": "OFF",
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("simulated-esp32")


def publish_state(client, device_id):
    state = DEVICES[device_id]
    topic = f"{PREFIX}/{device_id}/state"

    result = client.publish(topic, state, qos=1, retain=True)
    if result.rc == mqtt.MQTT_ERR_SUCCESS:
        log.info("%s state published: %s", device_id, state)


def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code.is_failure:
        log.error("MQTT connection failed: %s", reason_code)
        return

    log.info("Connected to Mosquitto at %s:%s", BROKER, PORT)

    for device_id in DEVICES:
        client.subscribe(f"{PREFIX}/{device_id}", qos=1)

    client.publish(f"{PREFIX}/status", "online", qos=1, retain=True)

    # Report the initial state of each simulated device.
    for device_id in DEVICES:
        publish_state(client, device_id)


def on_message(client, userdata, message):
    device_id = message.topic.removeprefix(f"{PREFIX}/")
    if device_id not in DEVICES:
        return

    try:
        command = message.payload.decode("utf-8").strip().upper()
    except UnicodeDecodeError:
        log.warning("Invalid command encoding on %s", message.topic)
        return

    if command not in ("ON", "OFF"):
        log.warning("Ignoring invalid command for %s: %r", device_id, command)
        return

    DEVICES[device_id] = command
    log.info("Command received: %s -> %s", device_id, command)

    # Simulate the ESP32 confirming the relay state.
    publish_state(client, device_id)


def main():
    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id="aeron-simulated-esp32",
    )

    # Mark the simulated ESP32 offline if its connection drops unexpectedly.
    client.will_set(
        f"{PREFIX}/status",
        payload="offline",
        qos=1,
        retain=True,
    )

    client.on_connect = on_connect
    client.on_message = on_message

    try:
        client.connect(BROKER, PORT, keepalive=30)
        log.info("Starting simulated ESP32. Press Ctrl+C to stop.")
        client.loop_forever()
    except KeyboardInterrupt:
        log.info("Stopping simulator...")
    finally:
        if client.is_connected():
            client.publish(
                f"{PREFIX}/status", "offline", qos=1, retain=True
            )
            time.sleep(0.3)
            client.disconnect()


if __name__ == "__main__":
    main()
