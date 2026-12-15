// 5-day forecast (expandable to 10) with a temperature range bar per day.
import WeatherIcon from "./WeatherIcon.jsx";
import { deg, shortDay, tempColor, toCelsius } from "../format.js";

export default function DailyForecast({ days, units, shown, onToggle, selected, onSelect, placeName }) {
  const visible = days.slice(0, shown);
  const lows = visible.map((d) => d.temp_min).filter((v) => v !== null);
  const highs = visible.map((d) => d.temp_max).filter((v) => v !== null);
  const floor = Math.min(...lows);
  const ceiling = Math.max(...highs);
  const span = ceiling - floor || 1;

  return (
    <section className="card" aria-labelledby="daily-title">
      <div className="card__head">
        <h2 id="daily-title">{placeName} {shown}-day forecast</h2>
        <span className="muted small">Tap a day for its hourly forecast</span>
      </div>
      <ol className="daily">
        {visible.map((day, i) => {
          const left = ((day.temp_min - floor) / span) * 100;
          const width = Math.max(((day.temp_max - day.temp_min) / span) * 100, 4);
          const from = tempColor(toCelsius(day.temp_min, units));
          const to = tempColor(toCelsius(day.temp_max, units));
          return (
            <li key={day.date}>
              <button
                type="button"
                className={`daily__row ${i === selected ? "is-selected" : ""}`}
                onClick={() => onSelect(i)}
                aria-pressed={i === selected}
              >
                <span className="daily__day">{i === 0 ? "Today" : shortDay(day.date)}</span>
                <WeatherIcon code={day.weather_code} size={36} title={day.conditions} />
                <span className={`daily__rain ${day.rain_chance >= 40 ? "is-wet" : ""}`}>
                  {day.rain_chance ?? 0}%
                </span>
                <span className="daily__low">{deg(day.temp_min)}</span>
                <span className="daily__bar" aria-hidden="true">
                  <span style={{ left: `${left}%`, width: `${width}%`, background: `linear-gradient(90deg, ${from}, ${to})` }} />
                </span>
                <span className="daily__high">{deg(day.temp_max)}</span>
              </button>
            </li>
          );
        })}
      </ol>
      {days.length > 5 ? (
        <button type="button" className="btn btn--dark" onClick={onToggle}>
          {shown > 5 ? "Show 5 days" : `Next ${days.length} days`}
        </button>
      ) : null}
    </section>
  );
}
