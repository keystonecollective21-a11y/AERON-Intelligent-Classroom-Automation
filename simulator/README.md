# Run Aeron without an ESP32

This simulator is the original `simulator/simulated_esp32.py` from your supplied Aeron ZIP. It replaces the ESP32 on MQTT so the existing dashboard and backend can be tested without relays or a board. It supports Fan 1, Light 1 and Light 2 ON/OFF commands, retained state confirmations, online status and an offline Last Will.

It is a command-line simulator, not a new dashboard button. It requires a real MQTT broker and the existing backend/database. It does not simulate electrical hardware, LCD, physical switches or energy readings.

## Setup (Windows PowerShell)

Use a separate test database and MQTT broker. Stop the physical ESP32 before using the same topic namespace: running both makes their states conflict. Simulator activity is stored in the backend just like device activity. Leave NTFY_TOPIC empty in the test backend to avoid test push notifications.

1. Start a local MQTT broker listening on `127.0.0.1:1883`, with local unauthenticated access. This original simulator uses plaintext local MQTT and does not implement broker credentials or TLS. Do not point it at your hosted TLS broker.
2. In `backend`, copy `.env.example` to `.env`. Fill in your test database, admin password and JWT secret. Set these broker values:

```dotenv
MQTT_HOST=127.0.0.1
MQTT_PORT=1883
MQTT_TLS=false
MQTT_USERNAME=
MQTT_PASSWORD=
MQTT_TOPIC_PREFIX=classroom
ENABLE_MQTT=true
NTFY_TOPIC=
```

3. From the extracted `aeron` folder, start the backend:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe migrate.py
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

4. In a second terminal, from the extracted `aeron` folder:

```powershell
.\backend\.venv\Scripts\python.exe .\simulator\simulated_esp32.py
```

5. In a third terminal, from the extracted `aeron` folder:

```powershell
cd frontend
npm ci
npm run dev
```

Open the local address printed by Vite, sign in with your configured admin password, and toggle the three devices. The simulator prints incoming commands and reports their states to the backend. Ctrl+C stops it; the dashboard should eventually show offline (the broker Last Will handles unexpected disconnects).

The simulator source has BROKER, PORT and PREFIX constants at the top. Keep them consistent with backend settings if changing the local endpoint. Clear any retained messages on the three command topics before testing; command messages must not be retained.

## Verification for this package

The simulator was recovered unchanged from your original archive and its Python syntax was checked. No live broker/database or end-to-end dashboard test was run for this package. Historical verification claims in the original root README describe the original project, not a new verification of this ZIP.
