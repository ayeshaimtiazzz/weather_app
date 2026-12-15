// Weather icons drawn in SVG, chosen from the WMO weather code.
import { useId } from "react";

const SUN = "#FDB813";
const CLOUD = "#B8C4D0";
const CLOUD_DARK = "#8796A6";
const RAIN = "#3D8FD1";
const MOON = "#C9D3DD";

export function iconKind(code, isDay = true) {
  if (code === null || code === undefined) return "cloud";
  if (code === 0) return isDay ? "clear-day" : "clear-night";
  if (code === 1 || code === 2) return isDay ? "partly-day" : "partly-night";
  if (code === 3) return "cloud";
  if (code === 45 || code === 48) return "fog";
  if (code >= 51 && code <= 57) return "drizzle";
  if ((code >= 61 && code <= 67) || (code >= 80 && code <= 82)) return "rain";
  if ((code >= 71 && code <= 77) || code === 85 || code === 86) return "snow";
  if (code >= 95) return "thunder";
  return "cloud";
}

function Sun({ cx = 32, cy = 32, r = 11 }) {
  const rays = Array.from({ length: 8 }, (_, i) => {
    const a = (i * Math.PI) / 4;
    return (
      <line key={i} x1={cx + Math.cos(a) * (r + 4)} y1={cy + Math.sin(a) * (r + 4)}
        x2={cx + Math.cos(a) * (r + 9)} y2={cy + Math.sin(a) * (r + 9)}
        stroke={SUN} strokeWidth="3" strokeLinecap="round" />
    );
  });
  return (
    <g>
      {rays}
      <circle cx={cx} cy={cy} r={r} fill={SUN} />
    </g>
  );
}

function Moon({ cx = 30, cy = 28, r = 13 }) {
  const id = `moon${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  return (
    <g>
      <mask id={id}>
        <rect width="64" height="64" fill="white" />
        <circle cx={cx + r * 0.55} cy={cy - r * 0.35} r={r * 0.85} fill="black" />
      </mask>
      <circle cx={cx} cy={cy} r={r} fill={MOON} mask={`url(#${id})`} />
    </g>
  );
}

function Cloud({ dx = 0, dy = 0, fill = CLOUD }) {
  return (
    <g fill={fill} transform={`translate(${dx} ${dy})`}>
      <circle cx="24" cy="38" r="9" />
      <circle cx="35" cy="32" r="12" />
      <circle cx="46" cy="39" r="8" />
      <rect x="16" y="37" width="38" height="11" rx="5.5" />
    </g>
  );
}

const Drops = ({ count = 3, long = true }) => (
  <g stroke={RAIN} strokeWidth="3" strokeLinecap="round">
    {Array.from({ length: count }, (_, i) => (
      <line key={i} x1={24 + i * 9} y1="50" x2={22 + i * 9} y2={long ? 58 : 54} />
    ))}
  </g>
);

export default function WeatherIcon({ code, isDay = true, size = 48, title }) {
  const kind = iconKind(code, isDay);
  let body;
  switch (kind) {
    case "clear-day":
      body = <Sun r={13} />;
      break;
    case "clear-night":
      body = <Moon cx={30} cy={32} r={18} />;
      break;
    case "partly-day":
      body = (<><Sun cx={24} cy={22} r={9} /><Cloud dx={4} dy={2} /></>);
      break;
    case "partly-night":
      body = (<><Moon cx={23} cy={22} r={13} /><Cloud dx={4} dy={2} /></>);
      break;
    case "fog":
      body = (
        <>
          <Cloud dy={-8} />
          <g stroke={CLOUD_DARK} strokeWidth="3" strokeLinecap="round">
            <line x1="14" y1="48" x2="50" y2="48" />
            <line x1="20" y1="55" x2="56" y2="55" />
          </g>
        </>
      );
      break;
    case "drizzle":
      body = (<><Cloud dy={-6} /><Drops long={false} /></>);
      break;
    case "rain":
      body = (<><Cloud dy={-6} fill={CLOUD_DARK} /><Drops /></>);
      break;
    case "snow":
      body = (
        <>
          <Cloud dy={-6} />
          <g fill="#9cc8ee">
            <circle cx="24" cy="52" r="2.6" /><circle cx="33" cy="57" r="2.6" /><circle cx="42" cy="52" r="2.6" />
          </g>
        </>
      );
      break;
    case "thunder":
      body = (
        <>
          <Cloud dy={-8} fill="#6f7f90" />
          <path d="M34 40 L27 52 H33 L29 61 L40 47 H34 L38 40Z" fill={SUN} />
        </>
      );
      break;
    default:
      body = <Cloud dy={-4} />;
  }
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" role="img" aria-label={title || kind}>
      {title ? <title>{title}</title> : null}
      {body}
    </svg>
  );
}
