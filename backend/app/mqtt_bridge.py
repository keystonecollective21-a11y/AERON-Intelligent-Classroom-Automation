
"""MQTT <-> Neon bridge.

Topics:
  classroom/<id>         Backend -> ESP32: ON | OFF
  classroom/<id>/state   ESP32 -> Backend: ON | OFF, retained
  classroom/status       ESP32 -> Backend: online | offline, retained
  classroom/telemetry    ESP32 -> Backend: JSON telemetry
  classroom/energy       ESP32 -> Backend: JSON energy measurements
"""

import asyncio
import logging
import ssl
import time

import paho.mqtt.client as mqtt

from . import db
from .config import settings
from .devices import DEVICES, LOCK_ID
from .notifier import notify
from .payload import parse_energy, parse_onoff, parse_telemetry
from .reconcile import Pending, reconcile

log = logging.getLogger("aeron.mqtt")

RECONNECT_GRACE_S = 20
ENERGY_STORE_EVERY_S = 60
POWER_ALERT_COOLDOWN_S = 1800

STATUS_TOPIC = f"{settings.topic_prefix}/status"
TELEMETRY_TOPIC = f"{settings.topic_prefix}/telemetry"
ENERGY_TOPIC = f"{settings.topic_prefix}/energy"


def cmd_topic(device_id: str) -> str:
    """Return the command topic for a registered device."""
    if device_id not in DEVICES:
        raise ValueError(f"Unknown device: {device_id}")
    return f"{settings.topic_prefix}/{device_id}"


def state_topic(device_id: str) -> str:
    """Return the confirmed-state topic for a registered device."""
    if device_id not in DEVICES:
        raise ValueError(f"Unknown device: {device_id}")
    return f"{settings.topic_prefix}/{device_id}/state"


class BridgeError(Exception):
    pass


class Bridge:
    def __init__(self):
        self.loop = None
        self.client = None
        self.broker_connected = False
        self.esp_online = None
        self.last_error = None
        self.last_device_message = None
        self.watching = False
        self._online_since = None
        self.telemetry = None
        self.last_energy = None
        self._energy_stored_at = float("-inf")
        self._power_alert_at = None
        self._sweeper = None

    # ---------- lifecycle ----------

    async def start(self) -> None:
        self.loop = asyncio.get_running_loop()

        client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=settings.mqtt_client_id,
        )

        if settings.mqtt_username:
            client.username_pw_set(
                settings.mqtt_username,
                settings.mqtt_password,
            )

        if settings.mqtt_tls:
            client.tls_set(cert_reqs=ssl.CERT_REQUIRED)

        client.reconnect_delay_set(min_delay=1, max_delay=30)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message

        client.connect_async(
            settings.mqtt_host,
            settings.mqtt_port,
            keepalive=30,
        )
        client.loop_start()

        self.client = client
        self._sweeper = asyncio.create_task(self._sweep())

    async def stop(self) -> None:
        if self._sweeper:
            self._sweeper.cancel()
            try:
                await self._sweeper
            except asyncio.CancelledError:
                pass

        if self.client:
            self.client.disconnect()
            self.client.loop_stop()
            self.client = None

        self.broker_connected = False

    # ---------- Paho callbacks: MQTT thread ----------

    def _on_connect(
        self, client, userdata, flags, reason_code, properties=None
    ):
        if reason_code.is_failure:
            self.last_error = f"mqtt_connect_{reason_code}"
            log.warning("MQTT connection refused: %s", reason_code)
            return

        self.broker_connected = True
        self.last_error = None

        topics = [
            (STATUS_TOPIC, 1),
            (TELEMETRY_TOPIC, 0),
            (ENERGY_TOPIC, 0),
        ]
        topics.extend((state_topic(device_id), 1) for device_id in DEVICES)

        client.subscribe(topics)
        log.info("MQTT connected; subscribed to %d topics", len(topics))

        self._submit(self._startup_check())

    def _on_disconnect(
        self, client, userdata, disconnect_flags, reason_code, properties=None
    ):
        self.broker_connected = False
        log.warning("MQTT disconnected: %s", reason_code)

    def _on_message(self, client, userdata, msg):
        self._submit(self._handle(msg.topic, msg.payload))

    def _submit(self, coroutine) -> None:
        if self.loop is None or self.loop.is_closed():
            coroutine.close()
            return

        future = asyncio.run_coroutine_threadsafe(coroutine, self.loop)
        future.add_done_callback(self._log_failure)

    def _log_failure(self, future) -> None:
        try:
            exception = future.exception()
        except asyncio.CancelledError:
            return

        if exception:
            self.last_error = type(exception).__name__
            log.error(
                "MQTT handler failed: %s",
                type(exception).__name__,
            )

    # ---------- message handlers: asyncio thread ----------

    async def _handle(self, topic: str, payload: bytes) -> None:
        if topic == STATUS_TOPIC:
            status = payload.decode("utf-8", errors="ignore").strip().lower()

            if status in ("online", "offline"):
                await self._set_online(status == "online")
            return

        if topic == TELEMETRY_TOPIC:
            telemetry = parse_telemetry(payload)
            if telemetry:
                telemetry["at"] = time.time()
                self.telemetry = telemetry
                self.last_device_message = telemetry["at"]
            return

        if topic == ENERGY_TOPIC:
            await self._handle_energy(payload)
            return

        for device_id in DEVICES:
            if topic == state_topic(device_id):
                state = parse_onoff(payload)
                if state is not None:
                    self.last_device_message = time.time()
                    await self._process({device_id: state})
                return

    async def _startup_check(self) -> None:
        await self._process({})


    async def _handle_energy(self, payload: bytes) -> None:
        energy = parse_energy(payload)
        if not energy:
            return

        self.last_device_message = time.time()
        self.last_energy = {**energy, "at": self.last_device_message}

        now_monotonic = time.monotonic()

        if now_monotonic - self._energy_stored_at >= ENERGY_STORE_EVERY_S:
            async with db.pool.connection() as conn:
                await conn.execute(
                    """
                    INSERT INTO energy_readings
                        (recorded_at, voltage_v, current_a, power_w, energy_kwh)
                    VALUES (now(), %s, %s, %s, %s)
                    """,
                    (
                        energy["voltage"],
                        energy["current"],
                        energy["power"],
                        energy["energy_kwh"],
                    ),
                )

            self._energy_stored_at = now_monotonic

        power_limit = settings.power_alert_w
        measured_power = energy.get("power")

        if power_limit > 0 and measured_power is not None:
            if measured_power > power_limit:
                if (
                    self._power_alert_at is None
                    or now_monotonic - self._power_alert_at
                    > POWER_ALERT_COOLDOWN_S
                ):
                    self._power_alert_at = now_monotonic
                    await notify(
                        "power_high",
                        "High power draw",
                        f"Measured {measured_power:.0f} W, above "
                        f"the {power_limit:.0f} W limit.",
                    )

    async def _set_online(self, online: bool) -> None:
        previous = self.esp_online
        self.esp_online = online

        if previous is not None and previous != online:
            if online:
                await notify(
                    "esp_online",
                    "Classroom controller is back online",
                    "The ESP32 reconnected.",
                )
            else:
                await notify(
                    "esp_offline",
                    "Classroom controller went offline",
                    "The ESP32 stopped responding. "
                    "Switches are disabled until it reconnects.",
                )

        if online:
            self._online_since = time.monotonic()

        async with db.pool.connection() as conn:
            async with conn.transaction():
                await conn.execute(
                    "SELECT pg_advisory_xact_lock(%s)",
                    (LOCK_ID,),
                )

                cursor = await conn.execute(
                    """
                    SELECT online
                    FROM connectivity_events
                    ORDER BY id DESC
                    LIMIT 1
                    """
                )
                last = await cursor.fetchone()

                if last is None or last["online"] != online:
                    await conn.execute(
                        "INSERT INTO connectivity_events (online) VALUES (%s)",
                        (online,),
                    )

    async def _process(self, observed: dict) -> int:
        """Reconcile observed device states and pending commands."""

        recently_reconnected = (
            self.esp_online is True
            and self._online_since is not None
            and time.monotonic() - self._online_since < RECONNECT_GRACE_S
        )

        async with db.pool.connection() as conn:
            async with conn.transaction():
                await conn.execute(
                    "SELECT pg_advisory_xact_lock(%s)",
                    (LOCK_ID,),
                )

                cursor = await conn.execute(
                    "SELECT extract(epoch FROM now()) AS t"
                )
                now = float((await cursor.fetchone())["t"])

                cursor = await conn.execute(
                    "SELECT device_id, state FROM device_state"
                )
                known = {
                    row["device_id"]: row["state"]
                    for row in await cursor.fetchall()
                }

                cursor = await conn.execute(
                    """
                    SELECT id, device_id, requested_state, source,
                           extract(epoch FROM requested_at) AS t
                    FROM command_requests
                    WHERE status = 'pending'
                    """
                )

                pending = [
                    Pending(
                        row["id"],
                        row["device_id"],
                        row["requested_state"],
                        row["source"],
                        float(row["t"]),
                    )
                    for row in await cursor.fetchall()
                ]

                result = reconcile(
                    known,
                    observed,
                    pending,
                    now,
                    settings.confirm_timeout_s,
                    recently_reconnected,
                )

                upsert_sql = """
                    INSERT INTO device_state (device_id, state)
                    VALUES (%s, %s)
                    ON CONFLICT (device_id)
                    DO UPDATE SET
                        state = EXCLUDED.state,
                        updated_at = now()
                """

                for device_id, state in result.baseline.items():
                    await conn.execute(
                        upsert_sql,
                        (device_id, bool(state)),
                    )

                for change in result.changes:
                    await conn.execute(
                        """
                        INSERT INTO device_events
                            (device_id, previous_state, new_state, source, command_id)
                        VALUES (%s, %s, %s, %s, %s)
                        """,
                        (
                            change.device_id,
                            change.previous,
                            change.new,
                            change.source,
                            change.command_id,
                        ),
                    )
                    await conn.execute(
                        upsert_sql,
                        (change.device_id, change.new),
                    )

                for command_id in result.confirmed:
                    await conn.execute(
                        """
                        UPDATE command_requests
                        SET status = 'confirmed', resolved_at = now()
                        WHERE id = %s AND status = 'pending'
                        """,
                        (command_id,),
                    )

                error = (
                    "timeout_no_confirmation"
                    if self.esp_online
                    else "device_offline"
                )

                for command_id in result.failed:
                    await conn.execute(
                        """
                        UPDATE command_requests
                        SET status = 'failed', error = %s, resolved_at = now()
                        WHERE id = %s AND status = 'pending'
                        """,
                        (error, command_id),
                    )

        pending_by_id = {command.id: command for command in pending}

        for command_id in result.failed:
            command = pending_by_id.get(command_id)

            if command and command.source == "automation":
                device_name = DEVICES.get(
                    command.device_id
                )
                name = device_name.name if device_name else command.device_id

                await notify(
                    "automation_failed",
                    "Scheduled action failed",
                    f"{name} {'ON' if command.requested_state else 'OFF'}: "
                    f"{error.replace('_', ' ')}.",
                )

        for change in result.changes:
            if change.source == "device" and change.device_id in DEVICES:
                device = DEVICES[change.device_id]
                await notify(
                    "device_changed",
                    f"{device.name} switched "
                    f"{'ON' if change.new else 'OFF'} at the device",
                    "The change was not made from the dashboard.",
                )

        remaining = len(
            {command.id for command in pending}
            - set(result.confirmed)
            - set(result.failed)
        )
        self.watching = remaining > 0

        return remaining

    async def _sweep(self) -> None:
        """Check pending commands without polling when idle."""
        while True:
            await asyncio.sleep(2)

            if not self.watching:
                continue

            try:
                await self._process({})
            except asyncio.CancelledError:
                raise
            except Exception as exception:
                self.last_error = type(exception).__name__
                log.error(
                    "Command reconciliation failed: %s",
                    type(exception).__name__,
                )

    # ---------- used by FastAPI ----------

    def publish_command(self, device_id: str, state: bool) -> None:
        if device_id not in DEVICES:
            raise BridgeError("unknown_device")

        if not self.client or not self.broker_connected:
            raise BridgeError("broker_unreachable")

        info = self.client.publish(
            cmd_topic(device_id),
            "ON" if state else "OFF",
            qos=1,
            retain=False,
        )

        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            raise BridgeError("publish_failed")

        self.watching = True
