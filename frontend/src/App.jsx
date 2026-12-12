import { useCallback, useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Fan, Lightbulb, LogOut, Loader2, TriangleAlert, Wifi, WifiOff } from "lucide-react";
import * as api from "./api";
import LiveData from "./components/LiveData";
import Schedules from "./components/Schedules";
import { BellButton, NotificationsPanel } from "./components/Notifications";
import UpgradePanel from "./components/UpgradePanel";

const FAILURES = {
  device_offline: "The ESP32 went offline before it could confirm.",
  timeout_no_confirmation: "The ESP32 did not confirm the change in time.",
  mqtt_error: "The MQTT broker rejected the command.",
};
const SOURCES = {
  web: "Web dashboard",
  device: "Changed at the device",
  automation: "Automation",
  api: "API",
  device_reconnect: "Device reconnected",
};

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const when = (iso) =>
  new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit", second: "2-digit" });

function Login({ onDone }) {
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.login(username, password);
      onDone();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="center">
      <form className="glass login" onSubmit={submit}>
        <h1 className="wordmark">Aeron</h1>
        <p className="muted">Sign in to control the classroom.</p>
        <label htmlFor="username">Username</label>
        <input id="username" autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} />
        <label htmlFor="pw">Password</label>
        <input id="pw" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} autoFocus />
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary" disabled={busy || !password}>{busy ? "Signing in…" : "Sign in"}</button>
      </form>
    </main>
  );
}

function Switch({ checked, disabled, label, onClick }) {
  return (
    <button type="button" role="switch" aria-checked={checked} aria-label={label} className={`switch ${checked ? "on" : ""}`} disabled={disabled} onClick={onClick}>
      <motion.span className="thumb" layout transition={{ type: "spring", stiffness: 600, damping: 34 }} />
    </button>
  );
}

function DeviceCard({ dev, online, busy, onToggle, canControl }) {
  const known = dev.state !== null;
  const pending = busy || Boolean(dev.pending);
  const Icon = dev.kind === "fan" ? Fan : Lightbulb;
  const label = pending ? "Waiting for the ESP32…" : !known ? "No status yet" : dev.state ? "On" : "Off";
  return (
    <section className={`glass card ${dev.state ? "lit" : ""}`} aria-busy={pending}>
      <div className="card-top">
        <Icon className={`icon ${dev.kind === "fan" && dev.state ? "spin" : ""}`} size={34} strokeWidth={1.6} aria-hidden="true" />
        <Switch checked={Boolean(dev.state)} disabled={!canControl || !online || !known || pending} label={`${dev.name} power`} onClick={() => onToggle(dev)} />
      </div>
      <h2>{dev.name}</h2>
      <p className={`state ${pending ? "wait" : ""}`}>
        {pending && <Loader2 size={16} className="loader" aria-hidden="true" />}
        {label}
      </p>
    </section>
  );
}

function Dashboard({ onLogout }) {
  const [profile, setProfile] = useState({role:"viewer",username:""});
  useEffect(() => { api.getMe().then(setProfile).catch(() => {}); }, []);
  const [data, setData] = useState(null);
  const [events, setEvents] = useState(null);
  const [energy, setEnergy] = useState(null);
  const [schedules, setSchedules] = useState(null);
  const [notes, setNotes] = useState(null);
  const [showNotes, setShowNotes] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [notice, setNotice] = useState("");
  const [sending, setSending] = useState({});

  const refresh = useCallback(async () => {
    try {
      const [d, a] = await Promise.all([api.getDevices(), api.getActivity(30)]);
      setData(d);
      setEvents(a.events);
      setLoadError("");
    } catch (e) {
      if (e.status === 401) onLogout();
      else setLoadError(e.message);
    }
  }, [onLogout]);

  useEffect(() => {
    refresh();
    const t = setInterval(() => !document.hidden && refresh(), 3000);
    return () => clearInterval(t);
  }, [refresh]);

  const loadEnergy = useCallback(
    () => api.getEnergy().then(setEnergy).catch(() => setEnergy({ available: false, reason: "Energy data could not be loaded." })), []);
  const loadSchedules = useCallback(() => api.getSchedules().then(setSchedules).catch(() => {}), []);
  const loadNotes = useCallback(() => api.getNotifications().then((r) => setNotes(r.notifications)).catch(() => {}), []);

  useEffect(() => {
    loadEnergy();
    loadSchedules();
    const t = setInterval(() => {
      if (document.hidden) return;
      loadEnergy();
      loadSchedules();
    }, 15000);
    return () => clearInterval(t);
  }, [loadEnergy, loadSchedules]);

  // While the notification list is open, reload it whenever the unread count changes.
  const unread = data?.unread_notifications ?? 0;
  useEffect(() => {
    if (!showNotes) return;
    loadNotes();
    if (unread > 0) api.markNotificationsRead().then(refresh).catch(() => {});
  }, [showNotes, unread, loadNotes, refresh]);

  async function toggle(dev) {
    setSending((s) => ({ ...s, [dev.id]: true }));
    setNotice("");
    try {
      const { command_id } = await api.sendCommand(dev.id, !dev.state);
      for (let i = 0; i < 15; i++) {
        await sleep(1000);
        const cmd = await api.getCommand(command_id);
        if (cmd.status === "failed") {
          setNotice(`${dev.name}: ${FAILURES[cmd.error] || "The command failed."}`);
          break;
        }
        if (cmd.status !== "pending") break;
      }
    } catch (e) {
      if (e.status === 401) return onLogout();
      setNotice(`${dev.name}: ${e.message}`);
    } finally {
      setSending((s) => ({ ...s, [dev.id]: false }));
      refresh();
    }
  }

  const online = data?.online === true;
  return (
    <main className="shell">
      <header className="top">
        <div><h1 className="wordmark">Aeron</h1><p className="muted small">{profile.username} · {profile.role}</p></div>
        <div className="top-actions">
          <span className={`pill ${data ? (online ? "ok" : "bad") : ""}`} role="status">
            {online ? <Wifi size={16} aria-hidden="true" /> : <WifiOff size={16} aria-hidden="true" />}
            {!data ? "Connecting…" : online ? "ESP32 online" : "ESP32 offline"}
          </span>
          <BellButton unread={showNotes ? 0 : unread} open={showNotes} onClick={() => setShowNotes((v) => !v)} />
          <button className="ghost" onClick={onLogout} aria-label="Sign out"><LogOut size={18} /></button>
        </div>
      </header>

      {loadError && <p className="banner bad" role="alert"><TriangleAlert size={18} /> {loadError}</p>}
      {data && !data.broker_ok && !loadError && <p className="banner wait" role="status"><TriangleAlert size={18} /> The server lost its link to the MQTT broker, so commands cannot be sent right now.</p>}
      {data && !online && <p className="banner wait" role="status">The ESP32 is offline, so switches are disabled. States below are the last confirmed ones.</p>}
      {notice && <p className="banner bad" role="alert"><TriangleAlert size={18} /> {notice}</p>}

      {!data && !loadError && <p className="muted">Loading devices…</p>}
      <div className="grid">
        {data?.devices.map((d) => <DeviceCard key={d.id} dev={d} online={online} busy={Boolean(sending[d.id])} canControl={profile.role !== "viewer"} onToggle={toggle} />)}
      </div>

      {showNotes && <NotificationsPanel items={notes} />}

      <div className="two">
        <section className="glass panel">
          <h2>Recent activity</h2>
          {events === null ? <p className="muted">Loading…</p> : events.length === 0 ? <p className="muted">No changes yet. Flip a switch and it will show up here.</p> : (
            <ul className="log">
              <AnimatePresence initial={false}>
                {events.map((e) => (
                  <motion.li key={e.id} layout initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }}>
                    <span className={`dot ${e.new_state ? "on" : ""}`} aria-hidden="true" />
                    <div>
                      <strong>{e.device_name}</strong> turned {e.new_state ? "on" : "off"}
                      <div className="muted small">{SOURCES[e.source] || e.source} · {when(e.occurred_at)}</div>
                    </div>
                  </motion.li>
                ))}
              </AnimatePresence>
            </ul>
          )}
        </section>

        <LiveData telemetry={data?.telemetry} online={online} energy={energy} />
      </div>

      {data && profile.role !== "viewer" && <Schedules devices={data.devices} data={schedules} onChanged={loadSchedules} />}
      <UpgradePanel role={profile.role} />
    </main>
  );
}

export default function App() {
  const [authed, setAuthed] = useState(Boolean(api.getToken()));
  const logout = useCallback(() => { api.clearToken(); setAuthed(false); }, []);
  return authed ? <Dashboard onLogout={logout} /> : <Login onDone={() => setAuthed(true)} />;
}
