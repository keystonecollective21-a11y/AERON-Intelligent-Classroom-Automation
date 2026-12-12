"""Device registry. Ids MUST match the relay ids in firmware/aeron_esp32/aeron_esp32.ino."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Device:
    id: str
    name: str
    kind: str


DEVICES = {
    "fan1":   Device("fan1",   "Fan 1",   "fan"),
    "light1": Device("light1", "Light 1", "light"),
    "light2": Device("light2", "Light 2", "light"),
}
LOCK_ID = 727001  # Postgres advisory lock: serialises API writes and MQTT handlers
