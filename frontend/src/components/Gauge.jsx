// Semicircle gauge. `value` null means "no reading": the arc stays empty and shows a dash.
export default function Gauge({ label, value, min = 0, max = 100, unit = "", digits = 0, hint }) {
  const has = typeof value === "number" && Number.isFinite(value);
  const pct = has ? Math.max(0, Math.min(1, (value - min) / (max - min))) * 100 : 0;
  return (
    <figure className="gauge" aria-label={`${label}: ${has ? value.toFixed(digits) + " " + unit : "no reading"}`}>
      <svg viewBox="0 0 100 58" role="img" aria-hidden="true">
        <path d="M10 50 A40 40 0 0 1 90 50" pathLength="100" className="g-track" />
        <path d="M10 50 A40 40 0 0 1 90 50" pathLength="100" className="g-fill" strokeDasharray={`${pct} 100`} />
      </svg>
      <div className="g-value">{has ? value.toFixed(digits) : "–"}<span className="g-unit">{has ? unit : ""}</span></div>
      <figcaption>{label}{hint ? <span className="muted small"> · {hint}</span> : null}</figcaption>
    </figure>
  );
}
