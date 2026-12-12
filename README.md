# Aeron – Smart Classroom Control (ESP32 + MQTT + FastAPI + Neon + React)

One fan and two lights, controlled from a phone or PC browser. This is a self-hosted alternative to Blynk: **no Blynk app, account or cloud is needed.** Everything below uses free services you create yourself.

## 0. Quick start (no Blynk)

1. **Neon** (free PostgreSQL): create a project, copy the connection string.
2. **MQTT broker** (replaces the Blynk cloud): create a free TLS broker (HiveMQ Cloud, EMQX Cloud, or your own Mosquitto) with two users, `aeron-esp32` and `aeron-backend` (section 2).
3. **Backend**: `cd backend`, copy `.env.example` to `.env`, fill it in, then `pip install -r requirements.txt && python migrate.py && uvicorn app.main:app --port 8000`.
4. **Dashboard**: `cd frontend && npm install && npm run dev`, open http://localhost:5173 (on your phone use your PC's LAN address, or deploy it, section 6).
5. **ESP32**: copy `firmware/aeron_esp32/secrets.example.h` to `secrets.h`, fill in Wi-Fi and broker details, upload with the Arduino IDE (section 3).
6. **Phone alerts (optional)**: set `NTFY_TOPIC` in `backend/.env` to a long random name and subscribe to it in the free ntfy app.

## Features

| Feature | How it works here |
|---|---|
| Fan, Light 1, Light 2 ON/OFF | Dashboard switches; each waits for the ESP32 to confirm |
| Real-time status | The ESP32 reports its actual relay state; page refreshes every 3 s |
| Remote control | Works from anywhere once the backend and dashboard are hosted online |
| Mobile dashboard | Responsive web page (switches, chips, gauges, chart); add it to the phone's home screen |
| Online / offline monitoring | MQTT Last Will; header pill, banner, history in Neon |
| Live data | Wi-Fi signal, uptime and free memory from the ESP32 every 30 s |
| Schedules and timers | Daily time + weekdays, or "after N minutes", for one or several devices; logged as source `automation` |
| Notifications and alerts | In-app bell + optional phone push (ntfy). Triggers: controller offline/online, failed or missed scheduled action, switch changed at the device, high power (optional) |
| Energy monitoring | Optional PZEM-004T v3 meter: power, voltage, current, kWh, chart. Shows nothing, never estimates, until a real meter reports |
| Event history | Every confirmed change, with source and time |
| Cloud connectivity | ESP32 ↔ MQTT broker ↔ backend ↔ Neon |
| Multiple devices | Section 7 (adding a device means editing 3 files) |

## 1. Architecture

```
 React dashboard ──HTTPS──► FastAPI ──MQTT (TLS)──► Broker ◄──MQTT (TLS)── ESP32 ──► 3 relays
                              │                                                  (Fan 1, Light 1, Light 2)
                              ▼
                       Neon PostgreSQL
```

- **Control path:** dashboard → `POST /api/devices/{id}/command` → backend publishes `ON`/`OFF` → ESP32 switches the relay.
- **Truth path:** ESP32 publishes the *actual* state (retained) → backend records it in Neon → dashboard shows it. The UI never shows a state the ESP32 did not report, and a failed or unanswered command is recorded as failed.
- **Automation path:** the backend scheduler fires through the same command path (`automation` source). Schedules are cached in memory, so Neon is only queried when something changes or fires.
- **No polling:** the backend only touches Neon when an MQTT message arrives or a command is waiting for confirmation, so Neon's compute can auto-suspend when the classroom is idle.

## 2. MQTT topics

| Topic | Direction | Payload | Retained |
|---|---|---|---|
| `classroom/fan1`, `classroom/light1`, `classroom/light2` | backend → ESP32 | `ON` / `OFF` | **never** |
| `classroom/<id>/state` | ESP32 → backend | `ON` / `OFF` (actual state) | yes |
| `classroom/status` | ESP32 → backend | `online`; broker sends `offline` as Last Will | yes |
| `classroom/telemetry` | ESP32 → backend | `{"rssi":-60,"uptime_s":123,"heap":200000}` every 30 s | no |
| `classroom/energy` | ESP32 → backend | `{"voltage":230.1,"current":0.52,"power":119.6,"energy_kwh":3.21}` (only with a meter) | no |

Commands are never retained, so a reboot can't replay an old "ON". The firmware also drops any command in the first 1.5 s after connecting as a second guard.

**Broker:** any broker with TLS and username/password works (a hosted one such as HiveMQ Cloud or EMQX Cloud, or your own Mosquitto). Check the provider's current free-tier terms yourself; I haven't verified them. Create two users and, if the broker supports ACLs, restrict them:

| User | May publish | May subscribe |
|---|---|---|
| `aeron-esp32` | `classroom/+/state`, `classroom/status`, `classroom/telemetry`, `classroom/energy` | `classroom/fan1`, `classroom/light1`, `classroom/light2` |
| `aeron-backend` | `classroom/fan1`, `classroom/light1`, `classroom/light2` | `classroom/+/state`, `classroom/status`, `classroom/telemetry`, `classroom/energy` |

## 3. Firmware (ESP32)

1. Arduino IDE → install the **ESP32 board package** and the **PubSubClient** library (Nick O'Leary).
2. In `firmware/aeron_esp32/`, copy `secrets.example.h` to `secrets.h` (git-ignored) and fill in Wi-Fi, broker host/port/user/password, and paste your broker's root CA certificate.
3. Check `config.h`: GPIOs (Fan 26, Light 1 27, Light 2 25), `RELAY_ACTIVE_LOW`, `TOPIC_PREFIX`.
4. Board **ESP32 Dev Module** → Upload → Serial Monitor at 115200.

Behaviour: relays start OFF at every boot; Wi-Fi and broker reconnect without blocking forever (each broker attempt is bounded by a 4 s socket timeout); the Last Will tells the backend when the ESP32 disappears; `FAILSAFE_OFF_AFTER_MS` (default 0 = hold state) optionally switches everything OFF after a long outage.

Wiring: opto-isolated relay modules with their own 5 V supply. For active-low modules add a 10 kΩ pull-up from each input to 3.3 V so relays stay OFF while the ESP32 boots.

## 4. Database (Neon)

1. Create a Neon project and copy the connection string (keep `sslmode=require`).
2. `cd backend && cp .env.example .env`, then fill it in.
3. `python migrate.py` creates: `devices`, `device_state`, `command_requests` (what was *requested*), `device_events` (confirmed changes only), `connectivity_events`, `energy_readings`, `schedules` and `notifications`.

## 5. Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python migrate.py
uvicorn app.main:app --reload --port 8000
```

Secrets live only in `backend/.env`. Run **one** backend instance; if you run several, a Postgres advisory lock prevents duplicate records, and each instance needs a unique `MQTT_CLIENT_ID` (the default is random).

| Endpoint | Auth | Purpose |
|---|---|---|
| `GET /api/health` | no | liveness |
| `POST /api/auth/login` | no | password → token (5 failures / 5 min per IP) |
| `GET /api/devices` | yes | states, ESP32 online, broker link, pending commands |
| `POST /api/devices/{id}/command` | yes | `{"state": true}`; ids `fan1`, `light1`, `light2` |
| `GET /api/commands/{id}`, `/api/commands` | yes | command outcome / history |
| `GET /api/activity` | yes | confirmed changes with source |
| `GET /api/connectivity` | yes | ESP32 online/offline history |
| `GET /api/energy?hours=24` | yes | `available:false` until a real meter reports; otherwise latest values, kWh used, chart points |
| `GET/POST /api/schedules`, `POST /api/schedules/{id}/enabled`, `DELETE /api/schedules/{id}` | yes | list / create (daily or timer, one or more devices) / pause / delete |
| `GET /api/notifications`, `POST /api/notifications/read` | yes | alert list / mark all read |
| `GET /api/diagnostics` | yes | DB latency, broker link, last device message |

Activity `source` values: `web` (dashboard command), `device` (state changed without a dashboard command), `device_reconnect` (state reported within 20 s of the ESP32 coming online, e.g. a reboot reset), `automation`/`api` (reserved).

## 6. Dashboard

```bash
cd frontend && npm install && npm run dev      # http://localhost:5173
```
Production: `npm run build`, host `dist/`, set `VITE_API_BASE` to the API origin and `CORS_ORIGINS` in the backend to the site origin. Serve both over HTTPS. The dashboard refreshes every 3 s and shows loading, waiting, success, error and offline states.

## 7. Optional hardware, and adding devices

**Energy meter (optional).** Wire a PZEM-004T v3 to the ESP32 (PZEM TX → GPIO 16 through a 5 V→3.3 V divider, PZEM RX → GPIO 17; see `config.h`), set `ENABLE_PZEM 1`, re-flash. The firmware reads it over Modbus (CRC-checked) every 10 s; the backend stores one reading a minute. Set `POWER_ALERT_W` for a high-power alert. Mains wiring must be done by a qualified electrician. Without a meter the Energy panel says so and shows no numbers.

**Adding a device.** (1) Add a row to `DEVICES` in `backend/app/devices.py`; (2) add it to the `devices` table (copy the `INSERT` in `001_init.sql` into a new migration file `003_...sql`; `kind` must be `fan` or `light`); (3) add a relay entry and GPIO in `aeron_esp32.ino` / `config.h`, and add its topics to your broker ACL. The dashboard, schedules and history pick it up automatically.

**Not included:** a native phone app (use the web page), physical wall switches, an LCD.

## 8. Tests

| # | Test | Expected |
|---|---|---|
| 1–3 | Toggle Fan 1 / Light 1 / Light 2 | Relay clicks; card shows "Waiting" then On/Off; activity row source "web" |
| 4 | Tap the same state twice quickly | One command in flight, no duplicate activity row |
| 5 | Unplug the ESP32 | Within the keepalive (~45 s) dashboard shows offline; switches disabled; POST returns 503; failed command stored |
| 6 | Replug it | Relays start OFF; dashboard shows OFF; connectivity events recorded |
| 7 | Turn the router off and on | ESP32 reconnects without rebooting |
| 8 | Block the ESP32 from answering | Command becomes "failed" after `CONFIRM_TIMEOUT_S` |
| 9 | Call any `/api/devices*` without a token | 401 |
| 10 | 6 wrong passwords | 429 |
| 11 | Search your repo and logs for broker/DB passwords | No matches |
| 12 | `cd backend && pytest` | all pass (reconcile, payload, schedule and telemetry tests) |
| 13 | `python tests/e2e_simulated_esp32.py` (API + local Mosquitto running, `CONFIRM_TIMEOUT_S=3`, takes ~2 min) | all checks pass |
| 14 | Add a daily schedule 2 minutes ahead | It switches on time; activity row source "Automation" |
| 15 | Add a 1-minute timer, then unplug the ESP32 before it fires | Alert "Scheduled action failed"; nothing switches |
| 16 | Unplug the ESP32 | Bell shows an "offline" alert (and a phone push if ntfy is set) |

## 9. Troubleshooting

- **Dashboard says ESP32 offline:** check Serial for `[wifi]` / `[mqtt] connect failed, state=N` (state -2 network, 4 bad credentials, 5 not authorised). Confirm `TOPIC_PREFIX` equals `MQTT_TOPIC_PREFIX`.
- **TLS connect fails:** wrong or missing root CA in `secrets.h`; check the ESP32's clock isn't needed for your broker's cert chain (it syncs via NTP only if you add it; hosted brokers usually work without).
- **Relay inverted:** flip `RELAY_ACTIVE_LOW`.
- **Relay clicks at boot:** add the pull-up (section 3).
- **Commands fail with `timeout_no_confirmation`:** the ESP32 is connected but not answering; check its subscriptions/ACLs, or raise `CONFIRM_TIMEOUT_S`.
- **"Can't reach the MQTT broker" in the dashboard:** check `MQTT_HOST/PORT/TLS/USERNAME/PASSWORD` and `/api/diagnostics`.
- **Neon connection errors after idle:** the pool recycles idle connections; keep `sslmode=require`.

## 10. Safety and honesty notes

- A software OFF is not electrical isolation. Isolate the circuit at the breaker before working on wiring.
- "Confirmed" means the ESP32 read its GPIO state back; it does not prove the relay contacts or connected load operated correctly. This build does not add load-feedback sensors.
- `MQTT_ALLOW_INSECURE_TLS` skips certificate checks. Leave it at 0.
- The new source code has been syntax-checked, but live Neon, broker, real ESP32, and electrical-load integration must be tested in the deployment environment.

## 11. Final-year software upgrade modules

This upgrade adds multi-user roles, timetable-based device automation using Aeron's existing scheduler, energy analytics and a seven-day statistical forecast, and PDF/Excel/CSV report exports. Existing device control, MQTT communication, schedules, notifications, activity history, and diagnostics are retained.

### Apply the upgrade

1. Back up the Neon database.
2. Copy `backend/.env.example` to `backend/.env` and configure the existing database, MQTT, `ADMIN_PASSWORD`, and a strong random `JWT_SECRET`.
3. Install dependencies: `pip install -r requirements.txt`.
4. Run migrations: `python migrate.py`. This applies `003_aeron_upgrade.sql` to add multi-user accounts and roles.
5. Start the API and React app using the original instructions.
6. Sign in as `admin` using the `ADMIN_PASSWORD` from `.env`. Create teacher/viewer accounts from User management.
7. Flash the sensor-free ESP32 relay firmware in `firmware/aeron_esp32/` after configuring `secrets.h`.
8. Continue to create daily schedules and timers in the existing Schedules section. The scheduler sends fan/light commands through MQTT at the configured times.
9. Energy forecasting and energy reports use existing stored energy-meter readings. The forecast is unavailable until there is enough real history; no sample readings are invented.

### New endpoints

| Endpoint | Role | Purpose |
|---|---|---|
| `GET /api/me` | Any signed-in user | Current user profile |
| `GET /api/users` | Admin | List users |
| `POST /api/users` | Admin | Create a user |
| `PATCH /api/users/{id}/active?active=true` | Admin | Activate/deactivate a user |
| `GET /api/energy/forecast` | Any signed-in user | Seven-day trend estimate from real energy history |
| `GET /api/reports/energy.pdf` | Any signed-in user | PDF energy report |
| `GET /api/reports/energy.xlsx` | Any signed-in user | Excel energy report |
| `GET /api/reports/energy.csv` | Any signed-in user | CSV energy report |

Roles: admin manages users; teacher controls devices and schedules; viewer has read-only access. Passwords are stored as PBKDF2-SHA256 hashes. The first administrator is bootstrapped from `ADMIN_PASSWORD` when the user table is empty.

### Automation and analytics behaviour

Classroom automation is timetable-based software automation: use existing daily schedules and timers to switch the fan and lights. It does not use occupancy detection, temperature thresholds, light-level thresholds, weather, or environmental sensor input. Energy forecasting uses a least-squares linear trend over measured daily energy-meter history; it is an estimate, not a trained deep-learning model or guaranteed bill.

### Hardware scope

The ESP32 firmware controls the existing fan and two light relays and publishes connectivity/diagnostic telemetry. It does not include temperature, humidity, PIR, LDR, occupancy, weather, or any new environmental sensor system. The existing optional PZEM energy meter support is retained solely for energy readings if that meter is already part of your setup. It is disabled by default in firmware.

Use low-voltage loads during initial relay testing. Mains wiring and any energy-meter installation must be completed by a qualified electrician.
#   A E R O N - I n t e l l i g e n t - C l a s s r o o m - A u t o m a t i o n  
 