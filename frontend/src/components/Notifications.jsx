import { Bell, BellRing, CircleAlert, CircleCheck, Zap } from "lucide-react";

const when = (iso) => new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
const ICON = { esp_offline: CircleAlert, automation_failed: CircleAlert, automation_missed: CircleAlert, power_high: Zap, esp_online: CircleCheck };
const BAD = new Set(["esp_offline", "automation_failed", "automation_missed", "power_high"]);

export function BellButton({ unread, open, onClick }) {
  const Icon = unread ? BellRing : Bell;
  return (
    <button className="ghost bell" onClick={onClick} aria-label={`Notifications${unread ? `, ${unread} unread` : ""}`} aria-expanded={open}>
      <Icon size={18} />
      {unread > 0 && <span className="badge" aria-hidden="true">{unread > 9 ? "9+" : unread}</span>}
    </button>
  );
}

export function NotificationsPanel({ items }) {
  return (
    <section className="glass panel" aria-label="Notifications">
      <h2><Bell size={18} aria-hidden="true" /> Notifications</h2>
      {items === null ? <p className="muted">Loading…</p> : items.length === 0 ? (
        <p className="muted">Nothing yet. You'll see alerts here when the controller goes offline, a scheduled action fails, or a switch is changed at the device.</p>
      ) : (
        <ul className="log">
          {items.map((n) => {
            const Icon = ICON[n.kind] || Bell;
            return (
              <li key={n.id}>
                <Icon size={18} className={BAD.has(n.kind) ? "bad-ink" : "ok-ink"} aria-hidden="true" style={{ marginTop: 3, flex: "none" }} />
                <div>
                  <strong>{n.title}</strong>
                  {n.body && <div className="muted small">{n.body}</div>}
                  <div className="muted small">{when(n.created_at)}{n.read ? "" : " · new"}</div>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
