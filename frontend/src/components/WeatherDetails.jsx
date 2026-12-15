// Detail tiles (humidity, wind, UV, ...), air quality and practical tips.
import Icon from "./Icons.jsx";
import { aqiTone, compass, hourLabel, num, toCelsius, uvLevel } from "../format.js";
import { ErrorBox } from "./Feedback.jsx";

function Tile({ icon, label, value, sub, tone }) {
  return (
    <div className="tile">
      <span className="tile__label">
        <Icon name={icon} size={18} /> {label}
      </span>
      <span className={`tile__value ${tone ? `tone-${tone}` : ""}`}>{value}</span>
      {sub ? <span className="tile__sub">{sub}</span> : null}
    </div>
  );
}

export function DetailsGrid({ current, today, labels }) {
  const uv = uvLevel(today?.uv_index_max);
  return (
    <section className="card" aria-labelledby="details-title">
      <h2 id="details-title">Weather today</h2>
      <div className="tiles">
        <Tile icon="thermometer" label="Feels like" value={`${num(current.feels_like)}${labels.temp}`} />
        <Tile icon="droplet" label="Humidity" value={`${num(current.humidity)}%`} />
        <Tile
          icon="wind"
          label="Wind"
          value={`${num(current.wind_speed)} ${labels.wind}`}
          sub={
            <>
              <span
                className="wind-arrow"
                style={{ transform: `rotate(${(current.wind_direction ?? 0) + 180}deg)` }}
                aria-hidden="true"
              >
                ↑
              </span>{" "}
              from the {compass(current.wind_direction)}
            </>
          }
        />
        <Tile icon="wind" label="Gusts" value={`${num(current.wind_gusts)} ${labels.wind}`} />
        <Tile icon="gauge" label="Pressure" value={`${num(current.pressure)} hPa`} />
        <Tile icon="cloud" label="Cloud cover" value={`${num(current.cloud_cover)}%`} />
        <Tile icon="sun" label="UV index (max)" value={num(today?.uv_index_max, 1)} sub={uv.label} tone={uv.tone} />
        <Tile icon="sunrise" label="Sunrise" value={hourLabel(today?.sunrise) || "–"} />
        <Tile icon="sunset" label="Sunset" value={hourLabel(today?.sunset) || "–"} />
        <Tile icon="umbrella" label="Rain today" value={`${num(today?.rain_total, 1)} ${labels.precip}`} sub={`${num(today?.rain_chance)}% chance`} />
      </div>
    </section>
  );
}

export function AirQualityCard({ air, error, onRetry }) {
  return (
    <section className="card air" aria-labelledby="air-title">
      <h2 id="air-title">Air quality</h2>
      {error ? (
        <ErrorBox error={error} onRetry={onRetry} compact />
      ) : !air ? (
        <p className="muted">Loading…</p>
      ) : (
        <>
          <div className="air__main">
            <span className={`air__badge tone-bg-${aqiTone(air.us_aqi)}`}>{num(air.us_aqi)}</span>
            <div>
              <strong>{air.category}</strong>
              <p className="muted">{air.advice}</p>
            </div>
          </div>
          <dl className="air__pollutants">
            <div><dt>PM2.5</dt><dd>{num(air.pm2_5, 1)} μg/m³</dd></div>
            <div><dt>PM10</dt><dd>{num(air.pm10, 1)} μg/m³</dd></div>
            <div><dt>Ozone</dt><dd>{num(air.ozone)} μg/m³</dd></div>
            <div><dt>NO₂</dt><dd>{num(air.nitrogen_dioxide)} μg/m³</dd></div>
          </dl>
          <p className="muted small">US AQI · 0–50 good, 51–100 moderate, above 150 unhealthy</p>
        </>
      )}
    </section>
  );
}

// Things a traveller might not think to check, worked out from the data
export function buildTips({ current, today, tomorrow, hours, air, units, labels }) {
  const tips = [];
  const c = (v) => (v === null || v === undefined ? null : toCelsius(v, units));
  const wetHour = (hours || []).find((h) => h.rain_chance >= 50);

  if (wetHour) {
    tips.push({ icon: "umbrella", text: `Take an umbrella: ${wetHour.rain_chance}% chance of rain around ${hourLabel(wetHour.time)}.` });
  } else if (today?.rain_chance >= 50) {
    tips.push({ icon: "umbrella", text: `Rain is likely today (${today.rain_chance}%).` });
  }
  if (today?.uv_index_max >= 6) {
    tips.push({ icon: "sun", text: `UV reaches ${num(today.uv_index_max, 0)} (${uvLevel(today.uv_index_max).label.toLowerCase()}): wear sunscreen and seek shade at midday.` });
  }
  if (c(today?.temp_min) !== null && c(today.temp_min) <= 2) {
    tips.push({ icon: "snow", text: "Near-freezing tonight: watch for frost and icy roads." });
  }
  if (c(current.feels_like) !== null && c(current.feels_like) >= 35) {
    tips.push({ icon: "flame", text: "It feels very hot: drink water and avoid hard exercise in the afternoon." });
  }
  const gustsKmh = units === "imperial" ? (current.wind_gusts ?? 0) * 1.609 : current.wind_gusts ?? 0;
  if (gustsKmh >= 50) {
    tips.push({ icon: "wind", text: `Strong gusts up to ${num(current.wind_gusts)} ${labels.wind}: secure loose items.` });
  }
  if (air?.us_aqi > 100) {
    tips.push({ icon: "leaf", text: `Air quality is ${air.category.toLowerCase()}: consider a mask and shorter time outdoors.` });
  }
  if (today && tomorrow && c(tomorrow.temp_max) !== null && c(today.temp_max) !== null) {
    const change = c(tomorrow.temp_max) - c(today.temp_max);
    if (change <= -5) tips.push({ icon: "thermometer", text: "Tomorrow will be noticeably cooler: pack an extra layer." });
    if (change >= 5) tips.push({ icon: "thermometer", text: "Tomorrow will be noticeably warmer than today." });
  }
  if (today && c(today.temp_max) - c(today.temp_min) >= 14) {
    tips.push({ icon: "thermometer", text: `Big swing today: ${num(today.temp_min)}${labels.temp} to ${num(today.temp_max)}${labels.temp}. Dress in layers.` });
  }
  if (tips.length === 0) tips.push({ icon: "check", text: "No weather worries today. Enjoy your day!" });
  return tips;
}

export function TipsCard({ tips }) {
  return (
    <section className="card" aria-labelledby="tips-title">
      <h2 id="tips-title">Good to know</h2>
      <ul className="tips">
        {tips.map((tip) => (
          <li key={tip.text}>
            <span className="tips__icon"><Icon name={tip.icon} size={18} /></span>
            {tip.text}
          </li>
        ))}
      </ul>
    </section>
  );
}
