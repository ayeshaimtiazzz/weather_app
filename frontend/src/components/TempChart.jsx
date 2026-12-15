// Daily min / max band with the mean line, for a saved record.
import { deg, mediumDate, shortDay } from "../format.js";

const W = 760;
const H = 260;
const PAD = { top: 20, right: 16, bottom: 34, left: 44 };

export default function TempChart({ temperatures, unit }) {
  const days = temperatures.filter((t) => t.temp_min !== null && t.temp_max !== null);
  if (days.length === 0) return <p className="muted">No temperatures saved.</p>;

  const low = Math.floor(Math.min(...days.map((d) => d.temp_min)) - 1);
  const high = Math.ceil(Math.max(...days.map((d) => d.temp_max)) + 1);
  const innerW = W - PAD.left - PAD.right;
  const innerH = H - PAD.top - PAD.bottom;
  const x = (i) => PAD.left + (days.length === 1 ? innerW / 2 : (i / (days.length - 1)) * innerW);
  const y = (t) => PAD.top + ((high - t) / (high - low || 1)) * innerH;

  const band =
    days.map((d, i) => `${x(i)},${y(d.temp_max)}`).join(" ") +
    " " +
    days.map((d, i) => `${x(i)},${y(d.temp_min)}`).reverse().join(" ");
  const mean = days
    .map((d, i) => (d.temp_mean === null ? null : `${x(i)},${y(d.temp_mean)}`))
    .filter(Boolean)
    .join(" ");

  const ticks = Array.from({ length: 5 }, (_, i) => low + ((high - low) * i) / 4);
  const labelEvery = Math.max(1, Math.ceil(days.length / 8));

  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Daily temperatures from ${mediumDate(days[0].date)} to ${mediumDate(days[days.length - 1].date)}`}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)} className="chart__grid" />
            <text x={PAD.left - 8} y={y(t) + 4} textAnchor="end" className="chart__axis">{deg(t)}</text>
          </g>
        ))}
        <polygon points={band} className="chart__band" />
        <polyline points={mean} className="chart__mean" />
        {days.map((d, i) =>
          i % labelEvery === 0 ? (
            <text key={d.date} x={x(i)} y={H - 10} textAnchor="middle" className="chart__axis">
              {days.length > 31 ? mediumDate(d.date).replace(/ \d{4}$/, "") : shortDay(d.date)}
            </text>
          ) : null,
        )}
        {days.length <= 31
          ? days.map((d, i) => <circle key={d.date} cx={x(i)} cy={y(d.temp_mean ?? (d.temp_min + d.temp_max) / 2)} r="3.5" className="chart__dot" />)
          : null}
      </svg>
      <figcaption className="chart__legend">
        <span><i className="swatch swatch--band" /> Daily low to high ({unit})</span>
        <span><i className="swatch swatch--mean" /> Daily mean</span>
      </figcaption>
    </figure>
  );
}
