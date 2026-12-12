"""One path for every command (dashboard, scheduler): record it, then publish it over MQTT."""
from . import db
from .devices import LOCK_ID, Device
from .mqtt_bridge import Bridge, BridgeError


class DispatchError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


async def dispatch(bridge: Bridge, dev: Device, state: bool, source: str) -> dict:
    """Returns {"command_id", "status"}. Raises DispatchError when nothing could be sent."""
    if not bridge.broker_connected:
        raise DispatchError(503, "The server can't reach the MQTT broker. Nothing was sent.")
    online = bridge.esp_online is True

    async with db.pool.connection() as conn:
        async with conn.transaction():
            await conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_ID,))
            if not online:
                row = await (await conn.execute(
                    "INSERT INTO command_requests (device_id, requested_state, source, status, error, resolved_at) "
                    "VALUES (%s, %s, %s, 'failed', 'device_offline', now()) RETURNING id",
                    (dev.id, state, source))).fetchone()
                command_id = row["id"]
            else:
                same = await (await conn.execute(
                    "SELECT id FROM command_requests WHERE device_id = %s AND status = 'pending' AND requested_state = %s",
                    (dev.id, state))).fetchone()
                if same:  # identical command already in flight: do not duplicate
                    return {"command_id": same["id"], "status": "pending"}
                await conn.execute(
                    "UPDATE command_requests SET status = 'superseded', resolved_at = now() WHERE device_id = %s AND status = 'pending'",
                    (dev.id,))
                row = await (await conn.execute(
                    "INSERT INTO command_requests (device_id, requested_state, source) VALUES (%s, %s, %s) RETURNING id",
                    (dev.id, state, source))).fetchone()
                command_id = row["id"]

    if not online:
        raise DispatchError(503, "The ESP32 is offline. Nothing was sent.")
    try:
        bridge.publish_command(dev.id, state)
    except BridgeError:
        async with db.pool.connection() as conn:
            await conn.execute(
                "UPDATE command_requests SET status = 'failed', error = 'mqtt_error', resolved_at = now() "
                "WHERE id = %s AND status = 'pending'", (command_id,))
        raise DispatchError(502, "The MQTT broker rejected the command.") from None
    return {"command_id": command_id, "status": "pending"}
