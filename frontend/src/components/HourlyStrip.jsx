// Scrollable hour-by-hour strip with a temperature line, as in a TV forecast.
import { useRef } from "react";
import WeatherIcon from "./WeatherIcon.jsx";
import Icon from "./Icons.jsx";
import { deg, hourLabel } from "../format.js";

const COLUMN = 84;   // px per hour
const CHART = 96;    // px for the temperature line

export default function HourlyStrip({ hours, nowHour }) {
  const scroller = useRef(null);
  if (!hours || hours.length === 0) return <p className="muted">No hourly data for this day.</p>;

  const temps = hours.map((h) => h.temperature).filter((t) => t !== null && t !== undefined);
  const low = Math.min(...temps);
  const high = Math.max(...temps);
  const y = (t) => (high === low ? CHART / 2 : 30 + ((high - t) / (high - low)) * (CHART - 46));
  const points = hours
    .map((h, i) => (h.temperature === null ? null : `${i * COLUMN + COLUMN / 2},${y(h.temperature)}`))
    .filter(Boolean)
    .join(" ");

  const scroll = (direction) =>
    scroller.current?.scrollBy({ left: direction * COLUMN * 4, behavior: "smooth" });

  return (
    <div className="hourly">
      <button type="button" className="hourly__arrow hourly__arrow--left" onClick={() => scroll(-1)} aria-label="Earlier hours">
        <Icon name="left" />
      </button>
      <div className="hourly__scroller" ref={scroller} tabIndex={0} aria-label="Hourly forecast">
        <div className="hourly__track" style={{ width: hours.length * COLUMN }}>
          {hours.map((h) => {
            const isNow = nowHour && h.time.slice(0, 13) === nowHour;
            return (
              <div key={h.time} className={`hourly__col ${isNow ? "is-now" : ""}`} style={{ width: COLUMN }}>
                <span className="hourly__time">{isNow ? "Now" : hourLabel(h.time)}</span>
                <WeatherIcon code={h.weather_code} isDay={h.is_day !== 0} size={40} title={h.conditions} />
                <span className={`hourly__rain ${h.rain_chance >= 40 ? "is-wet" : ""}`}>
                  {h.rain_chance ? `${h.rain_chance}%` : " "}
                </span>
              </div>
            );
          })}
          <svg className="hourly__chart" width={hours.length * COLUMN} height={CHART} aria-hidden="true">
            <polyline points={points} fill="none" stroke="#8cbf8c" strokeWidth="3" strokeLinejoin="round" />
            {hours.map((h, i) =>
              h.temperature === null ? null : (
                <g key={h.time}>
                  <circle cx={i * COLUMN + COLUMN / 2} cy={y(h.temperature)} r="4.5" fill="#8cbf8c" />
                  <text x={i * COLUMN + COLUMN / 2} y={y(h.temperature) - 12} textAnchor="middle" className="hourly__temp">
                    {deg(h.temperature)}
                  </text>
                </g>
              ),
            )}
          </svg>
        </div>
      </div>
      <button type="button" className="hourly__arrow hourly__arrow--right" onClick={() => scroll(1)} aria-label="Later hours">
        <Icon name="right" />
      </button>
    </div>
  );
}
