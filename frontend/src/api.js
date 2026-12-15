// Every call to the FastAPI backend goes through request(), so errors
// always arrive as an ApiError with a readable message.

import { APP_NAME } from "./config.js";

export const API_URL = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const TIMEOUT_MS = 25000;

export class ApiError extends Error {
  constructor(message, { status = 0, kind = "http", detail = null } = {}) {
    super(message);
    this.status = status;  // 0 when the server could not be reached
    this.kind = kind;      // "http" | "network" | "timeout"
    this.detail = detail;  // the server's original "detail", if any
  }
}

function buildUrl(path, params) {
  const url = new URL(API_URL + path);
  for (const [key, value] of Object.entries(params || {})) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) value.forEach((v) => url.searchParams.append(key, v));
    else url.searchParams.set(key, value);
  }
  return url.toString();
}

// FastAPI sends "detail" as text, as an object (409 candidates), or as a
// list of validation problems (422). Turn each into one sentence.
function messageFrom(detail, status) {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d) => {
        const field = (d.loc || []).filter((p) => p !== "body" && p !== "query").join(".");
        return field ? `${field}: ${d.msg}` : d.msg;
      })
      .join(" ");
  }
  if (detail && typeof detail === "object" && detail.message) return detail.message;
  return `The server answered with an error (HTTP ${status}).`;
}

export async function request(path, { method = "GET", params, body } = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  let response;
  try {
    response = await fetch(buildUrl(path, params), {
      method,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });
  } catch (error) {
    if (error.name === "AbortError") {
      throw new ApiError("The server took too long to answer. Please try again.", { kind: "timeout" });
    }
    throw new ApiError(`Can't reach the ${APP_NAME} server at ${API_URL}. Is the backend running?`, {
      kind: "network",
    });
  } finally {
    clearTimeout(timer);
  }

  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(messageFrom(data?.detail, response.status), {
      status: response.status,
      detail: data?.detail ?? null,
    });
  }
  return data;
}

export const api = {
  // Live weather
  searchLocations: (q, limit = 5) => request("/locations/search", { params: { q, limit } }),
  current: (location, units) => request("/weather/current", { params: { location, units } }),
  forecast: (location, units, days = 10, hourlyDate) =>
    request("/weather/forecast", { params: { location, units, days, hourly_date: hourlyDate } }),
  airQuality: (location) => request("/weather/air-quality", { params: { location } }),
  detectLocation: () => request("/location/detect"),
  food: (location, units, limit = 6, days = 5) =>
    request("/food", { params: { location, units, limit, days } }),

  // Saved records (CRUD)
  listRecords: (limit, offset) => request("/records", { params: { limit, offset } }),
  getRecord: (id) => request(`/records/${id}`),
  createRecord: (body) => request("/records", { method: "POST", body }),
  updateRecord: (id, body) => request(`/records/${id}`, { method: "PATCH", body }),
  deleteRecord: (id) => request(`/records/${id}`, { method: "DELETE" }),
  saveSearch: (location, units, days = 5) =>
    request("/records/from-search", { method: "POST", body: { location, units, days } }),

  // Extras
  recordMap: (id) => request(`/records/${id}/map`),

  // Read-only database viewer
  dbTables: () => request("/db/tables"),
  dbRows: (table, { limit = 25, offset = 0, column, value } = {}) =>
    request(`/db/tables/${encodeURIComponent(table)}`, { params: { limit, offset, column, value } }),

  // Export links (the browser downloads these directly)
  exportUrl: (format, ids = []) => buildUrl("/export/records", { format, ids }),
  recordExportUrl: (id, format) => buildUrl(`/export/records/${id}`, { format }),
};