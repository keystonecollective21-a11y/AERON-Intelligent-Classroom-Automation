# End-to-end check with a simulated ESP32. Needs the API (port 8000), a local MQTT broker on 1883 (MQTT_TLS=false)
# and CONFIRM_TIMEOUT_S=3. Run: python tests/e2e_simulated_esp32.py  (about 2 minutes). Not collected by pytest.
import json, threading, time, urllib.request
import paho.mqtt.client as mqtt

API = "http://127.0.0.1:8000"
P = "classroom"
state = {"fan1": "OFF", "light1": "OFF", "light2": "OFF"}
respond = {"on": True}

def http(method, path, body=None, token=None):
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req) as r: return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read())

# --- simulated ESP32 ---
esp = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="sim-esp32")
esp.will_set(f"{P}/status", "offline", qos=1, retain=True)
def on_msg(c, u, m):
    dev = m.topic.split("/")[1]
    if respond["on"] and dev in state:
        state[dev] = m.payload.decode().upper()
        c.publish(f"{P}/{dev}/state", state[dev], qos=1, retain=True)
esp.on_message = on_msg
esp.connect("127.0.0.1", 1883); esp.loop_start()
esp.publish(f"{P}/status", "online", qos=1, retain=True)
for d in state:
    esp.subscribe(f"{P}/{d}", 1); esp.publish(f"{P}/{d}/state", "OFF", qos=1, retain=True)
time.sleep(1.5)

def check(label, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + label, extra); 
    if not cond: global failed; failed = True
failed = False

_, tok = http("POST", "/api/auth/login", {"password": "hunter2hunter2"}); T = tok["token"]
s, d = http("GET", "/api/devices", token=T)
check("online + baseline states", d["online"] and all(x["state"] is False for x in d["devices"]), str([x["state"] for x in d["devices"]]))
check("no events from baseline", http("GET", "/api/activity", token=T)[1]["events"] == [])

# 1) web command -> confirmed, attributed to web
s, r = http("POST", "/api/devices/fan1/command", {"state": True}, T); cid = r["command_id"]
check("command accepted", s == 202)
time.sleep(1.5)
c = http("GET", f"/api/commands/{cid}", token=T)[1]
check("command confirmed", c["status"] == "confirmed", c["status"])
ev = http("GET", "/api/activity", token=T)[1]["events"]
check("one confirmed event, source=web", len(ev) == 1 and ev[0]["source"] == "web" and ev[0]["new_state"] is True and ev[0]["command_id"] == cid, str(ev[:1]))

# 2) same command again -> confirmed, NO duplicate event
s, r = http("POST", "/api/devices/fan1/command", {"state": True}, T); time.sleep(1.5)
check("repeat command confirmed", http("GET", f"/api/commands/{r['command_id']}", token=T)[1]["status"] == "confirmed")
check("no duplicate event", len(http("GET", "/api/activity", token=T)[1]["events"]) == 1)

time.sleep(21)  # let the 20 s reconnect grace window pass
# 3) change made at the device (not via the dashboard) -> source=device
esp.publish(f"{P}/light1/state", "ON", qos=1, retain=True); state["light1"] = "ON"; time.sleep(1.5)
ev = http("GET", "/api/activity", token=T)[1]["events"]
check("outside change logged as device", ev[0]["device_id"] == "light1" and ev[0]["source"] == "device", str(ev[0]["source"]))

# 4) ESP32 stops answering -> command times out and fails
respond["on"] = False
s, r = http("POST", "/api/devices/light2/command", {"state": True}, T); time.sleep(6)
c = http("GET", f"/api/commands/{r['command_id']}", token=T)[1]
check("unanswered command fails", c["status"] == "failed" and c["error"] == "timeout_no_confirmation", f'{c["status"]}/{c["error"]}')
check("failed command not in activity", all(e["device_id"] != "light2" for e in http("GET", "/api/activity", token=T)[1]["events"]))
check("UI state still OFF", [x for x in http("GET", "/api/devices", token=T)[1]["devices"] if x["id"] == "light2"][0]["state"] is False)

# 5) ESP32 goes offline (Last Will) -> commands rejected, failure recorded
esp.publish(f"{P}/status", "offline", qos=1, retain=True); time.sleep(1.2)
s, r = http("POST", "/api/devices/fan1/command", {"state": False}, T)
check("offline -> 503", s == 503, str(r))
d = http("GET", "/api/devices", token=T)[1]
check("dashboard says offline", d["online"] is False)

# 6) reconnect: online then state reset to OFF -> logged as device_reconnect
respond["on"] = True
esp.publish(f"{P}/status", "online", qos=1, retain=True); time.sleep(0.3)
state["fan1"] = "OFF"; esp.publish(f"{P}/fan1/state", "OFF", qos=1, retain=True); time.sleep(1.5)
ev = http("GET", "/api/activity", token=T)[1]["events"]
check("reboot reset logged as device_reconnect", ev[0]["device_id"] == "fan1" and ev[0]["source"] == "device_reconnect", str(ev[0]["source"]))
conn = http("GET", "/api/connectivity", token=T)[1]["events"]
check("connectivity history online/offline/online", [e["online"] for e in conn][:3] == [True, False, True], str([e["online"] for e in conn]))

# 7) telemetry + energy from the ESP32, timer automation, notifications
esp.publish(f"{P}/telemetry", json.dumps({"rssi": -55, "uptime_s": 42, "heap": 200000})); time.sleep(0.8)
tel = http("GET", "/api/devices", token=T)[1]["telemetry"]
check("live telemetry shown", tel and tel["rssi"] == -55, str(tel))
esp.publish(f"{P}/energy", json.dumps({"voltage": 231.0, "current": 0.5, "power": 115.5, "energy_kwh": 1.25})); time.sleep(0.8)
en = http("GET", "/api/energy", token=T)[1]
check("energy stored and served", en.get("available") and en["latest"]["power"] == 115.5 and len(en["readings"]) >= 1, str(en)[:120])
s, r = http("POST", "/api/schedules", {"device_ids": ["light2"], "state": True, "kind": "timer", "in_minutes": 1}, T)
check("timer created", s == 201, str(r))
s, r2 = http("POST", "/api/schedules", {"device_ids": ["light2"], "state": True, "kind": "daily", "time": "99:99", "days": [0]}, T)
check("bad time rejected", s == 422)
state["light2"] = "OFF"
time.sleep(95)  # scheduler ticks every 15 s; timer is due after 60 s
ev = http("GET", "/api/activity", token=T)[1]["events"]
check("timer switched light2 (source automation)", any(e["device_id"] == "light2" and e["source"] == "automation" and e["new_state"] for e in ev), str(ev[:2]))
sched = http("GET", "/api/schedules", token=T)[1]["schedules"]
check("timer marked done", all(x["done"] for x in sched if x["kind"] == "once"), str(sched))
notes = http("GET", "/api/notifications", token=T)[1]["notifications"]
check("offline/online alerts recorded", {"esp_offline", "esp_online"} <= {n["kind"] for n in notes}, str([n["kind"] for n in notes]))
check("unread count in /api/devices", http("GET", "/api/devices", token=T)[1]["unread_notifications"] >= 1)
http("POST", "/api/notifications/read", token=T)
check("mark read", http("GET", "/api/devices", token=T)[1]["unread_notifications"] == 0)

# 8) auth
check("no token -> 401", http("GET", "/api/devices")[0] == 401)
esp.loop_stop()
print("RESULT:", "FAILED" if failed else "ALL PASSED")
