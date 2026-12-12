
import json
import os
import threading

import paho.mqtt.client as mqtt
import psycopg
from dotenv import load_dotenv

load_dotenv()

HOST = os.getenv("MQTT_HOST", "127.0.0.1")
PORT = int(os.getenv("MQTT_PORT", "1883"))
PREFIX = os.getenv("MQTT_TOPIC_PREFIX", "classroom").strip("/")
DATABASE_URL = os.environ["DATABASE_URL"]

client = mqtt.Client(
    mqtt.CallbackAPIVersion.VERSION2,
    client_id="aeron-backend"
)
db_lock = threading.Lock()


def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code.is_failure:
        print("MQTT connection failed:", reason_code)
        return

    print("Aeron backend connected to MQTT")
    client.subscribe(f"{PREFIX}/status", qos=1)


def on_message(client, userdata, msg):
    try:
        data = json.loads(msg.payload.decode("utf-8"))
        device = data.get("device")
        state = data.get("state")

        if device not in ("fan", "light1", "light2"):
            return
        if state not in ("ON", "OFF"):
            return

        with db_lock:
            with psycopg.connect(DATABASE_URL) as conn:
                conn.execute(
                    """
                    INSERT INTO device_activity
                        (device, state, source)
                    VALUES (%s, %s, %s)
                    """,
                    (device, state, "esp32"),
                )

        print(f"Logged {device}: {state}")

    except Exception as exc:
        print("MQTT status/database error:", exc)


client.on_connect = on_connect
client.on_message = on_message


def start_mqtt():
    client.connect(HOST, PORT, 60)
    client.loop_start()


def stop_mqtt():
    client.disconnect()
    client.loop_stop()


def set_device(device, state):
    if device not in ("fan", "light1", "light2"):
        raise ValueError("Invalid device")

    state = state.upper()
    if state not in ("ON", "OFF"):
        raise ValueError("State must be ON or OFF")

    info = client.publish(
        f"{PREFIX}/command/{device}",
        json.dumps({"state": state}),
        qos=1
    )

    if info.rc != mqtt.MQTT_ERR_SUCCESS:
        raise RuntimeError("MQTT publish failed")
