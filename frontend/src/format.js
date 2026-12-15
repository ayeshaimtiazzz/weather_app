// Small display helpers shared by the pages.
import { useEffect, useState } from "react";

export const UNIT_LABELS = {
  metric: { temp: "°C", wind: "km/h", precip: "mm" },
  imperial: { temp: "°F", wind: "mph", precip: "in" },
};

export const deg = (value) => (value === null || value === undefined ? "–" : `${Math.round(value)}°`);

export const num = (value, digits = 0) =>
  value === null || value === undefined ? "–" : Number(value).toFixed(digits);

export const hourLabel = (iso) => (iso ? iso.slice(11, 16) : "");

const asDate = (isoDate) => new Date(`${isoDate.slice(0, 10)}T12:00:00`);

// "2026-12-05" -> "Sat 05"
export const shortDay = (isoDate) =>
  asDate(isoDate).toLocaleDateString("en-GB", { weekday: "short", day: "2-digit" });

// "2026-12-05" -> "Saturday 5 December"
export const longDay = (isoDate) =>
  asDate(isoDate).toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });

// "2026-12-05" -> "5 Dec 2026"
export const mediumDate = (isoDate) =>
  isoDate ? asDate(isoDate).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "–";

export function compass(degrees) {
  if (degrees === null || degrees === undefined) return "–";
  const points = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"];
  return points[Math.round((((degrees % 360) + 360) % 360) / 22.5) % 16];
}

export function uvLevel(uv) {
  if (uv === null || uv === undefined) return { label: "–", tone: "muted" };
  if (uv < 3) return { label: "Low", tone: "good" };
  if (uv < 6) return { label: "Moderate", tone: "fair" };
  if (uv < 8) return { label: "High", tone: "poor" };
  if (uv < 11) return { label: "Very high", tone: "bad" };
  return { label: "Extreme", tone: "bad" };
}

export function aqiTone(aqi) {
  if (aqi === null || aqi === undefined) return "muted";
  if (aqi <= 50) return "good";
  if (aqi <= 100) return "fair";
  if (aqi <= 150) return "poor";
  return "bad";
}

export const toCelsius = (value, units) => (units === "imperial" ? ((value - 32) * 5) / 9 : value);

// Colour for a temperature (°C): blue when cold, green when mild, amber when hot
const STOPS = [
  [-10, [77, 124, 201]],
  [5, [96, 170, 196]],
  [15, [134, 190, 140]],
  [24, [205, 190, 80]],
  [32, [232, 140, 60]],
];
export function tempColor(celsius) {
  if (celsius <= STOPS[0][0]) return `rgb(${STOPS[0][1]})`;
  for (let i = 1; i < STOPS.length; i++) {
    const [t1, c1] = STOPS[i];
    const [t0, c0] = STOPS[i - 1];
    if (celsius <= t1) {
      const k = (celsius - t0) / (t1 - t0);
      return `rgb(${c0.map((c, j) => Math.round(c + (c1[j] - c) * k)).join(",")})`;
    }
  }
  return `rgb(${STOPS[STOPS.length - 1][1]})`;
}

export function localISODate(offsetDays = 0) {
  const d = new Date();
  d.setDate(d.getDate() + offsetDays);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export const daysBetween = (start, end) => Math.round((asDate(end) - asDate(start)) / 86400000) + 1;

// localStorage can be missing or blocked (private mode): never let it crash the app
export function useStoredState(key, initial) {
  const [value, setValue] = useState(() => {
    try {
      const saved = window.localStorage.getItem(key);
      return saved === null ? initial : JSON.parse(saved);
    } catch {
      return initial;
    }
  });
  useEffect(() => {
    try {
      window.localStorage.setItem(key, JSON.stringify(value));
    } catch {
      /* storage unavailable: keep the value in memory only */
    }
  }, [key, value]);
  return [value, setValue];
}
