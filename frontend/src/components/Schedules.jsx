import { useState } from "react";
import { CalendarClock, Timer, Trash2 } from "lucide-react";
import * as api from "../api";

const DAYS = ["M", "T", "W", "T", "F", "S", "S"];
const DAY_LONG = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const QUICK = [15, 30, 60, 120];
const when = (iso) => new Date(iso).toLocaleString(undefined, { weekday: "short", hour: "numeric", minute: "2-digit" });

function countdown(iso) {
  const s = Math.round((new Date(iso).getTime() - Date.now()) / 1000);
  if (s <= 0) return "due now";
  if (s < 3600) return `in ${Math.max(1, Math.round(s / 60))} min`;
  return `in ${Math.floor(s / 3600)} h ${Math.round((s % 3600) / 60)} min`;
}

function Row({ s, onToggle, onDelete }) {
  const verb = s.state ? "ON" : "OFF";
  return (
    <li className="sched-row">
      <div>
        <strong>{s.device_name} {verb}</strong>
        <div className="muted small">
          {s.kind === "daily"
            ? `${s.when}${s.enabled && s.next_run ? ` · next ${when(s.next_run)}` : s.enabled ? "" : " · paused"}`
            : s.done ? "Timer finished" : `Timer ${countdown(s.next_run)}`}
        </div>
      </div>
      <div className="row-actions">
        {s.kind === "daily" && (
          <button type="button" role="switch" aria-checked={s.enabled} aria-label={`${s.device_name} ${verb} schedule enabled`}
                  className={`switch small-switch ${s.enabled ? "on" : ""}`} onClick={() => onToggle(s)}>
            <span className="thumb" />
          </button>
        )}
        <button type="button" className="ghost" aria-label={`Delete ${s.device_name} ${verb} schedule`} onClick={() => onDelete(s)}>
          <Trash2 size={16} />
        </button>
      </div>
    </li>
  );
}

export default function Schedules({ devices, data, onChanged }) {
  const [ids, setIds] = useState([]);
  const [state, setState] = useState(true);
  const [mode, setMode] = useState("daily");
  const [time, setTime] = useState("07:30");
  const [days, setDays] = useState([0, 1, 2, 3, 4]);
  const [minutes, setMinutes] = useState(30);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const toggleIn = (list, set, v) => set(list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);

  async function run(fn) {
    setError("");
    try { await fn(); await onChanged(); } catch (e) { setError(e.message); }
  }

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    await run(() => api.createSchedules(
      mode === "daily"
        ? { device_ids: ids, state, kind: "daily", time, days }
        : { device_ids: ids, state, kind: "timer", in_minutes: Number(minutes) }));
    setBusy(false);
  }

  const ready = ids.length > 0 && (mode === "timer" ? Number(minutes) >= 1 : days.length > 0 && time);
  const list = data?.schedules;
  return (
    <section className="glass panel">
      <h2><CalendarClock size={18} aria-hidden="true" /> Schedules &amp; timers</h2>

      <form className="sched-form" onSubmit={submit}>
        <fieldset>
          <legend>Devices</legend>
          <div className="chips">
            {devices.map((d) => (
              <button key={d.id} type="button" className={`chip ${ids.includes(d.id) ? "sel" : ""}`} aria-pressed={ids.includes(d.id)} onClick={() => toggleIn(ids, setIds, d.id)}>{d.name}</button>
            ))}
          </div>
        </fieldset>
        <fieldset>
          <legend>Action</legend>
          <div className="chips">
            <button type="button" className={`chip ${state ? "sel" : ""}`} aria-pressed={state} onClick={() => setState(true)}>Turn ON</button>
            <button type="button" className={`chip ${!state ? "sel" : ""}`} aria-pressed={!state} onClick={() => setState(false)}>Turn OFF</button>
          </div>
        </fieldset>
        <fieldset>
          <legend>When</legend>
          <div className="chips">
            <button type="button" className={`chip ${mode === "daily" ? "sel" : ""}`} aria-pressed={mode === "daily"} onClick={() => setMode("daily")}><CalendarClock size={14} aria-hidden="true" /> At a time</button>
            <button type="button" className={`chip ${mode === "timer" ? "sel" : ""}`} aria-pressed={mode === "timer"} onClick={() => setMode("timer")}><Timer size={14} aria-hidden="true" /> After a delay</button>
          </div>
          {mode === "daily" ? (
            <div className="when">
              <label htmlFor="sched-time" className="sr">Time</label>
              <input id="sched-time" type="time" value={time} onChange={(e) => setTime(e.target.value)} required />
              <div className="chips days">
                {DAYS.map((d, i) => (
                  <button key={i} type="button" className={`chip day ${days.includes(i) ? "sel" : ""}`} aria-pressed={days.includes(i)} aria-label={DAY_LONG[i]} onClick={() => toggleIn(days, setDays, i)}>{d}</button>
                ))}
              </div>
            </div>
          ) : (
            <div className="when">
              <label htmlFor="sched-min" className="sr">Minutes from now</label>
              <input id="sched-min" type="number" min="1" max="1440" value={minutes} onChange={(e) => setMinutes(e.target.value)} />
              <span className="muted">minutes from now</span>
              <div className="chips">{QUICK.map((q) => <button key={q} type="button" className="chip" onClick={() => setMinutes(q)}>{q < 60 ? `${q} min` : `${q / 60} h`}</button>)}</div>
            </div>
          )}
        </fieldset>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary" disabled={busy || !ready}>{busy ? "Saving…" : "Add"}</button>
        <p className="muted small">Times use the server clock ({data?.timezone || "…"}). The ESP32 must be online when an action is due; otherwise you get an alert and nothing is switched.</p>
      </form>

      {list === undefined || list === null ? <p className="muted">Loading…</p> : list.length === 0 ? <p className="muted">No schedules yet.</p> : (
        <ul className="sched-list">
          {list.map((s) => (
            <Row key={s.id} s={s}
                 onToggle={(x) => run(() => api.setScheduleEnabled(x.id, !x.enabled))}
                 onDelete={(x) => run(() => api.deleteSchedule(x.id))} />
          ))}
        </ul>
      )}
    </section>
  );
}
