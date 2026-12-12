import json
import math


def parse_onoff(payload) -> bool | None:
    """b'ON'/'on'/b'1' -> True, b'OFF'/'off'/b'0' -> False, anything else -> None."""
    if isinstance(payload, (bytes, bytearray)):
        payload = payload.decode("utf-8", errors="ignore")
    text = str(payload).strip().upper()
    if text in ("ON", "1", "TRUE"):
        return True
    if text in ("OFF", "0", "FALSE"):
        return False
    return None


# Plausible limits; anything outside is ignored rather than stored.
ENERGY_LIMITS = {"voltage": (0, 500), "current": (0, 100), "power": (0, 30000), "energy_kwh": (0, 10_000_000)}


def parse_energy(payload) -> dict | None:
    """JSON from the meter -> {voltage, current, power, energy_kwh} (floats or None), or None if unusable."""
    try:
        data = json.loads(payload)
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    out = {}
    for key, (lo, hi) in ENERGY_LIMITS.items():
        v = data.get(key)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi:
            v = None
        out[key] = v
    return out if any(v is not None for v in out.values()) else None


def parse_telemetry(payload) -> dict | None:
    try:
        data = json.loads(payload)
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    out = {}
    for key in ("rssi", "uptime_s", "heap"):
        v = data.get(key)
        out[key] = v if isinstance(v, int) and not isinstance(v, bool) else None
    return out


def cmd_topic(device_id: str) -> str:
    return f"{settings.topic_prefix}/{device_id}"


def state_topic(device_id: str) -> str:
    return f"{settings.topic_prefix}/{device_id}/state"
