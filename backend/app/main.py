import logging
import time

from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from . import auth, db
from .commands import DispatchError, dispatch
from .config import settings
from .devices import DEVICES
from .mqtt_bridge import Bridge
from .scheduler import Scheduler
from .schedule import ScheduleIn, describe_days, days_to_mask, mask_to_days, next_daily_run
from .security import hash_password, verify_password, current_user, admin_user, control_user
from .features import router as upgrade_router
import jwt

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("aeron")
TZ = ZoneInfo(settings.timezone)
MAX_SCHEDULES = 50


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.open_pool(settings.database_url)
    # Preserve the original password-only admin login as the first-run bootstrap.
    async with db.pool.connection() as conn:
        count = (await (await conn.execute("SELECT count(*) AS n FROM app_users")).fetchone())["n"]
        if count == 0:
            await conn.execute("INSERT INTO app_users(username,password_hash,role) VALUES('admin',%s,'admin')", (hash_password(settings.admin_password),))
    app.state.bridge = Bridge()
    app.state.scheduler = Scheduler(app.state.bridge)
    if settings.enable_mqtt:
        await app.state.bridge.start()
    app.state.scheduler.start()
    try:
        yield
    finally:
        await app.state.scheduler.stop()
        await app.state.bridge.stop()
        await db.close_pool()


app = FastAPI(title="Aeron API", version="3.0.0", lifespan=lifespan)
app.include_router(upgrade_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


class LoginIn(BaseModel):
    username: str = "admin"
    password: str


class CommandIn(BaseModel):
    state: bool


def _device(device_id: str):
    dev = DEVICES.get(device_id)
    if not dev:
        raise HTTPException(404, "Unknown device.")
    return dev


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.post("/api/auth/login")
async def login(body: LoginIn, request: Request):
    async with db.pool.connection() as conn:
        user = await (await conn.execute("SELECT username,password_hash,active FROM app_users WHERE username=%s", (body.username,))).fetchone()
    if not user or not user["active"] or not verify_password(body.password, user["password_hash"]):
        # Retain the original IP-based throttling behaviour for failed attempts.
        auth.reject_login(request)
    auth.clear_login_failures(request)
    exp = int(time.time()) + settings.token_ttl_min * 60
    token = jwt.encode({"sub": user["username"], "exp": exp}, settings.jwt_secret, algorithm="HS256")
    return {"token": token, "expires_in_min": settings.token_ttl_min}


@app.get("/api/devices")
async def list_devices(request: Request, _: str = Depends(auth.require_auth)):
    bridge: Bridge = request.app.state.bridge
    async with db.pool.connection() as conn:
        states = {r["device_id"]: r for r in await (await conn.execute("SELECT device_id, state, updated_at FROM device_state")).fetchall()}
        pend = {r["device_id"]: r for r in await (await conn.execute("SELECT id, device_id, requested_state FROM command_requests WHERE status = 'pending'")).fetchall()}
        unread = (await (await conn.execute("SELECT count(*) AS n FROM notifications WHERE NOT read")).fetchone())["n"]
    tel = bridge.telemetry
    return {
        "online": bridge.esp_online is True,
        "broker_ok": bridge.broker_connected,
        "unread_notifications": unread,
        "timezone": settings.timezone,
        "telemetry": ({"rssi": tel["rssi"], "uptime_s": tel["uptime_s"], "heap": tel["heap"],
                       "age_s": round(time.time() - tel["at"], 1)} if tel else None),
        "devices": [
            {
                "id": d.id,
                "name": d.name,
                "kind": d.kind,
                "state": states[d.id]["state"] if d.id in states else None,
                "updated_at": states[d.id]["updated_at"] if d.id in states else None,
                "pending": {"id": pend[d.id]["id"], "requested_state": pend[d.id]["requested_state"]} if d.id in pend else None,
            }
            for d in DEVICES.values()
        ],
    }


@app.post("/api/devices/{device_id}/command", status_code=202)
async def send_command(device_id: str, body: CommandIn, request: Request, _: dict = Depends(control_user)):
    dev = _device(device_id)
    try:
        return await dispatch(request.app.state.bridge, dev, body.state, "web")
    except DispatchError as e:
        raise HTTPException(e.status, e.message) from None


@app.get("/api/commands/{command_id}")
async def get_command(command_id: int, _: str = Depends(auth.require_auth)):
    async with db.pool.connection() as conn:
        row = await (await conn.execute("SELECT id, device_id, requested_state, status, error, requested_at, resolved_at FROM command_requests WHERE id = %s", (command_id,))).fetchone()
    if not row:
        raise HTTPException(404, "Command not found.")
    return row


@app.get("/api/commands")
async def list_commands(limit: int = Query(50, ge=1, le=200), _: str = Depends(auth.require_auth)):
    async with db.pool.connection() as conn:
        rows = await (await conn.execute("SELECT id, device_id, requested_state, source, status, error, requested_at, resolved_at FROM command_requests ORDER BY id DESC LIMIT %s", (limit,))).fetchall()
    return {"commands": rows}


@app.get("/api/activity")
async def activity(limit: int = Query(50, ge=1, le=200), device_id: str | None = None, _: str = Depends(auth.require_auth)):
    if device_id:
        _device(device_id)
    sql = ("SELECT e.id, e.device_id, d.name AS device_name, e.previous_state, e.new_state, e.source, e.command_id, e.occurred_at "
           "FROM device_events e JOIN devices d ON d.id = e.device_id "
           + ("WHERE e.device_id = %s " if device_id else "")
           + "ORDER BY e.occurred_at DESC, e.id DESC LIMIT %s")
    params = (device_id, limit) if device_id else (limit,)
    async with db.pool.connection() as conn:
        rows = await (await conn.execute(sql, params)).fetchall()
    return {"events": rows}


@app.get("/api/connectivity")
async def connectivity(request: Request, limit: int = Query(50, ge=1, le=200), _: str = Depends(auth.require_auth)):
    async with db.pool.connection() as conn:
        rows = await (await conn.execute("SELECT id, online, occurred_at FROM connectivity_events ORDER BY id DESC LIMIT %s", (limit,))).fetchall()
    return {"online_now": request.app.state.bridge.esp_online, "events": rows}


def _num(v):
    return float(v) if v is not None else None


@app.get("/api/energy")
async def energy(request: Request, hours: int = Query(24, ge=1, le=168), _: str = Depends(auth.require_auth)):
    async with db.pool.connection() as conn:
        rows = await (await conn.execute(
            "SELECT recorded_at, voltage_v, current_a, power_w, energy_kwh FROM energy_readings "
            "WHERE recorded_at > now() - make_interval(hours => %s) ORDER BY recorded_at", (hours,))).fetchall()
    live = request.app.state.bridge.last_energy
    if not rows and not live:
        return {"available": False, "reason": "No energy meter is reporting. Only measured values are ever shown; none are estimated."}
    step = max(1, len(rows) // 240)  # keep the chart light
    readings = [{"t": r["recorded_at"], "voltage": _num(r["voltage_v"]), "current": _num(r["current_a"]),
                 "power": _num(r["power_w"]), "kwh": _num(r["energy_kwh"])} for r in rows[::step]]
    kwh_used = None
    kwhs = [r["energy_kwh"] for r in rows if r["energy_kwh"] is not None]
    if len(kwhs) >= 2 and kwhs[-1] >= kwhs[0]:  # a meter reset would make this negative: show nothing
        kwh_used = round(float(kwhs[-1] - kwhs[0]), 3)
    latest = None
    if live and time.time() - live["at"] < 120:
        latest = {k: live[k] for k in ("voltage", "current", "power", "energy_kwh")}
        latest["age_s"] = round(time.time() - live["at"], 1)
    return {"available": True, "hours": hours, "latest": latest, "kwh_used": kwh_used, "readings": readings}


# ---------- schedules / timers ----------
def _schedule_row(r, now):
    if r["kind"] == "daily":
        nxt = next_daily_run(r["time_of_day"], r["days"], now, TZ) if r["enabled"] else None
        when = f"{describe_days(r['days'])} at {r['time_of_day'].strftime('%H:%M')}"
    else:
        nxt = r["run_at"] if r["last_fired_at"] is None else None
        when = "Timer"
    return {
        "id": r["id"], "device_id": r["device_id"], "device_name": DEVICES[r["device_id"]].name if r["device_id"] in DEVICES else r["device_id"],
        "state": r["requested_state"], "kind": r["kind"], "when": when,
        "time": r["time_of_day"].strftime("%H:%M") if r["time_of_day"] else None,
        "days": mask_to_days(r["days"]), "enabled": r["enabled"],
        "next_run": nxt, "last_fired_at": r["last_fired_at"],
        "done": r["kind"] == "once" and r["last_fired_at"] is not None,
    }


@app.get("/api/schedules")
async def list_schedules(_: str = Depends(auth.require_auth)):
    async with db.pool.connection() as conn:
        rows = await (await conn.execute(
            "SELECT id, device_id, requested_state, kind, time_of_day, days, run_at, enabled, last_fired_at "
            "FROM schedules ORDER BY (kind = 'once' AND last_fired_at IS NOT NULL), id")).fetchall()
    now = datetime.now(timezone.utc)
    return {"timezone": settings.timezone, "schedules": [_schedule_row(r, now) for r in rows]}


@app.post("/api/schedules", status_code=201)
async def create_schedules(body: ScheduleIn, request: Request, _: dict = Depends(control_user)):
    for dev_id in body.device_ids:
        _device(dev_id)
    ids = list(dict.fromkeys(body.device_ids))  # drop duplicates, keep order
    async with db.pool.connection() as conn:
        await conn.execute("DELETE FROM schedules WHERE kind = 'once' AND last_fired_at < now() - interval '1 day'")
        n = (await (await conn.execute("SELECT count(*) AS n FROM schedules")).fetchone())["n"]
        if n + len(ids) > MAX_SCHEDULES:
            raise HTTPException(400, f"Too many schedules (limit {MAX_SCHEDULES}). Delete some first.")
        created = []
        async with conn.transaction():
            for dev_id in ids:
                if body.kind == "daily":
                    row = await (await conn.execute(
                        "INSERT INTO schedules (device_id, requested_state, kind, time_of_day, days) VALUES (%s, %s, 'daily', %s, %s) RETURNING id",
                        (dev_id, body.state, body.parsed_time(), days_to_mask(set(body.days))))).fetchone()
                else:
                    run_at = datetime.now(timezone.utc) + timedelta(minutes=body.in_minutes)
                    row = await (await conn.execute(
                        "INSERT INTO schedules (device_id, requested_state, kind, run_at) VALUES (%s, %s, 'once', %s) RETURNING id",
                        (dev_id, body.state, run_at))).fetchone()
                created.append(row["id"])
    request.app.state.scheduler.invalidate()
    return {"ids": created}


class EnabledIn(BaseModel):
    enabled: bool


@app.post("/api/schedules/{schedule_id}/enabled")
async def set_schedule_enabled(schedule_id: int, body: EnabledIn, request: Request, _: dict = Depends(control_user)):
    async with db.pool.connection() as conn:
        cur = await conn.execute("UPDATE schedules SET enabled = %s WHERE id = %s AND kind = 'daily' RETURNING id", (body.enabled, schedule_id))
        if not await cur.fetchone():
            raise HTTPException(404, "Only existing daily schedules can be switched on or off.")
    request.app.state.scheduler.invalidate()
    return {"ok": True}


@app.delete("/api/schedules/{schedule_id}")
async def delete_schedule(schedule_id: int, request: Request, _: dict = Depends(control_user)):
    async with db.pool.connection() as conn:
        cur = await conn.execute("DELETE FROM schedules WHERE id = %s RETURNING id", (schedule_id,))
        if not await cur.fetchone():
            raise HTTPException(404, "Schedule not found.")
    request.app.state.scheduler.invalidate()
    return {"ok": True}


# ---------- notifications ----------
@app.get("/api/notifications")
async def list_notifications(limit: int = Query(30, ge=1, le=100), _: str = Depends(auth.require_auth)):
    async with db.pool.connection() as conn:
        rows = await (await conn.execute(
            "SELECT id, kind, title, body, read, created_at FROM notifications ORDER BY id DESC LIMIT %s", (limit,))).fetchall()
    return {"notifications": rows}


@app.post("/api/notifications/read")
async def mark_notifications_read(_: str = Depends(auth.require_auth)):
    async with db.pool.connection() as conn:
        await conn.execute("UPDATE notifications SET read = true WHERE NOT read")
    return {"ok": True}


@app.get("/api/diagnostics")
async def diagnostics(request: Request, _: str = Depends(auth.require_auth)):
    b: Bridge = request.app.state.bridge
    t0 = time.perf_counter()
    async with db.pool.connection() as conn:
        await conn.execute("SELECT 1")
    return {
        "database_ms": round((time.perf_counter() - t0) * 1000, 1),
        "broker_connected": b.broker_connected,
        "esp32_online": b.esp_online,
        "last_device_message": b.last_device_message,
        "scheduler_error": request.app.state.scheduler.last_error,
        "last_error": b.last_error,
        "commands_pending": b.watching,
    }
