import { Activity, Zap } from "lucide-react";
import Gauge from "./Gauge";

const when = (iso) => new Date(iso).toLocaleString(undefined, { hour: "numeric", minute: "2-digit" });

function uptime(s) {
  if (s == null) return "–";
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  return d ? `${d}d ${h}h` : h ? `${h}h ${m}m` : `${m}m`;
}

// Power-over-time line chart from measured readings only.
function PowerChart({ readings }) {
  const pts = readings.filter((r) => typeof r.power === "number");
  if (pts.length < 2) return <p className="muted small">The chart appears after a few minutes of readings.</p>;
  const W = 600, H = 150, pad = 4;
  const t0 = new Date(pts[0].t).getTime(), t1 = new Date(pts[pts.length - 1].t).getTime();
  const maxP = Math.max(10, ...pts.map((p) => p.power));
  const x = (p) => pad + ((new Date(p.t).getTime() - t0) / Math.max(1, t1 - t0)) * (W - 2 * pad);
  const y = (p) => H - pad - (p.power / maxP) * (H - 2 * pad);
  const line = pts.map((p, i) => `${i ? "L" : "M"}${x(p).toFixed(1)} ${y(p).toFixed(1)}`).join(" ");
  const area = `${line} L${x(pts[pts.length - 1]).toFixed(1)} ${H - pad} L${x(pts[0]).toFixed(1)} ${H - pad} Z`;
  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label={`Power over time, peak ${maxP.toFixed(0)} watts`}>
        <path d={area} className="c-area" />
        <path d={line} className="c-line" vectorEffect="non-scaling-stroke" />
      </svg>
      <figcaption className="muted small">
        <span>{when(pts[0].t)}</span><span>peak {maxP.toFixed(0)} W</span><span>{when(pts[pts.length - 1].t)}</span>
      </figcaption>
    </figure>
  );
}

export default function LiveData({ telemetry, online, energy }) {
  const fresh = telemetry && telemetry.age_s < 120;
  const rssi = fresh ? telemetry.rssi : null;
  const signal = rssi == null ? null : Math.max(0, Math.min(100, 2 * (rssi + 100))); // -100 dBm = 0 %, -50 dBm = 100 %
  const latest = energy?.available ? energy.latest : null;
  return (
    <section className="glass panel">
      <h2><Activity size={18} aria-hidden="true" /> Live data</h2>
      <div className="gauges">
        <Gauge label="Wi-Fi signal" value={signal} unit="%" hint={rssi != null ? `${rssi} dBm` : online ? "waiting" : "offline"} />
        {energy?.available && (
          <>
            <Gauge label="Power" value={latest?.power ?? null} max={Math.max(1000, Math.ceil((latest?.power ?? 0) / 500) * 500)} unit="W" />
            <Gauge label="Voltage" value={latest?.voltage ?? null} min={180} max={260} unit="V" digits={0} />
            <Gauge label="Current" value={latest?.current ?? null} max={Math.max(5, Math.ceil(latest?.current ?? 0))} unit="A" digits={2} />
          </>
        )}
      </div>
      <p className="muted small">
        {fresh ? `Controller uptime ${uptime(telemetry.uptime_s)} · free memory ${Math.round(telemetry.heap / 1024)} KB` : "No recent data from the controller."}
      </p>

      <h2 className="sub"><Zap size={18} aria-hidden="true" /> Energy</h2>
      {energy?.available ? (
        <>
          <p>
            {energy.kwh_used != null ? <>Used in the last {energy.hours} h: <strong>{energy.kwh_used} kWh</strong>. </> : null}
            {latest ? null : <span className="muted">No live reading right now (meter or controller offline).</span>}
          </p>
          <PowerChart readings={energy.readings} />
        </>
      ) : (
        <p className="muted">{energy?.reason || "Loading…"} Fit a PZEM-004T meter and set <code>ENABLE_PZEM</code> in the firmware (see README) to see power, voltage, current and kWh here.</p>
      )}
    </section>
  );
}
