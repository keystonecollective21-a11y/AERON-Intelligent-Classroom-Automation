"""Runs schedules and timers.

Schedules are cached in memory and the database is only touched when the cache is stale
(startup, or after the API changed a schedule) or when a schedule actually fires, so Neon can
still auto-suspend while nothing is happening. Every action goes through the same command path
as the dashboard and is recorded with source 'automation'.
"""
import asyncio
import dataclasses
import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from . import db
from .commands import DispatchError, dispatch
from .config import settings
from .devices import DEVICES
from .notifier import notify
from .schedule import Sched, evaluate

log = logging.getLogger("aeron.scheduler")
TICK_S = 15
TZ = ZoneInfo(settings.timezone)


class Scheduler:
    def __init__(self, bridge):
        self.bridge = bridge
        self.cache: list[Sched] = []
        self._dirty = True
        self._task = None
        self.last_error = None

    def start(self) -> None:
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()

    def invalidate(self) -> None:
        self._dirty = True

    async def _load(self) -> None:
        async with db.pool.connection() as conn:
            rows = await (await conn.execute(
                "SELECT id, device_id, requested_state, kind, time_of_day, days, run_at, last_fired_at "
                "FROM schedules WHERE enabled")).fetchall()
        self.cache = [Sched(r["id"], r["device_id"], r["requested_state"], r["kind"], r["time_of_day"],
                            r["days"], r["run_at"], r["last_fired_at"]) for r in rows]
        self._dirty = False

    async def _loop(self) -> None:
        while True:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self.last_error = type(e).__name__
                log.error("Scheduler error: %s", type(e).__name__)
            await asyncio.sleep(TICK_S)

    async def tick(self, now: datetime | None = None) -> None:
        if self._dirty:
            await self._load()
        now = now or datetime.now(timezone.utc)
        for s in list(self.cache):
            result = evaluate(s, now, TZ)
            if result:
                await self._fire(s, result[0], result[1], now)

    async def _fire(self, s: Sched, action: str, instant: datetime, now: datetime) -> None:
        # Claim the run in the database first, so it can never fire twice (even across instances).
        async with db.pool.connection() as conn:
            cur = await conn.execute(
                "UPDATE schedules SET last_fired_at = %s, enabled = (kind = 'daily') "
                "WHERE id = %s AND enabled AND (last_fired_at IS NULL OR last_fired_at < %s) RETURNING id",
                (now, s.id, instant))
            claimed = await cur.fetchone()
        if not claimed:
            self._dirty = True
            return
        if s.kind == "once":
            self.cache = [c for c in self.cache if c.id != s.id]
        else:
            self.cache = [dataclasses.replace(c, last_fired_at=now) if c.id == s.id else c for c in self.cache]

        dev = DEVICES.get(s.device_id)
        if dev is None:
            return
        what = f"{dev.name} {'ON' if s.requested_state else 'OFF'}"
        if action == "missed":
            await notify("automation_missed", "Scheduled action missed", f"{what} was due while the server was not running, so it was skipped.")
            return
        try:
            await dispatch(self.bridge, dev, s.requested_state, "automation")
            log.info("Scheduled action sent: %s", what)
        except DispatchError as e:
            await notify("automation_failed", "Scheduled action failed", f"{what}: {e.message}")
