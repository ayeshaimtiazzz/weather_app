// The big "now" card at the top of the weather page.
import WeatherIcon from "./WeatherIcon.jsx";
import Icon from "./Icons.jsx";
import { deg, hourLabel, num } from "../format.js";

export default function CurrentCard({ place, current, today, labels, status, original }) {
  const night = current.is_day === false;
  return (
    <section className={`hero ${night ? "hero--night" : "hero--day"}`} aria-label="Current weather">
      <div className="hero__top">
        <div>
          <p className="hero__place">
            <Icon name="pin" size={18} />
            <span>
              {place.name}
              {place.country && place.country !== "Unknown" ? `, ${place.country}` : ""}
            </span>
          </p>
          <p className="hero__temp">{deg(current.temperature)}</p>
        </div>
        <div className="hero__condition">
          <WeatherIcon code={current.weather_code} isDay={!night} size={112} title={current.conditions} />
          <span>{current.conditions}</span>
        </div>
      </div>

      <ul className="hero__facts">
        <li>Feels like <strong>{deg(current.feels_like)}</strong></li>
        {today ? <li>High <strong>{deg(today.temp_max)}</strong></li> : null}
        {today ? <li>Low <strong>{deg(today.temp_min)}</strong></li> : null}
      </ul>
      <ul className="hero__facts">
        {today ? <li>Chance of rain <strong>{num(today.rain_chance)}%</strong></li> : null}
        <li>
          <strong>
            {num(today ? today.rain_total : current.precipitation, 1)} {labels.precip}
          </strong>{" "}
          today
        </li>
        <li>Wind <strong>{num(current.wind_speed)} {labels.wind}</strong></li>
      </ul>

      <p className="hero__meta">
        Updated {hourLabel(current.time)} local time · {place.display_name}
        {status === "corrected" ? ` · showing results for “${place.name}” instead of “${original}”` : ""}
      </p>
    </section>
  );
}
