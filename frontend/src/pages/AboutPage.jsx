import Icon from "../components/Icons.jsx";
import { API_URL } from "../api.js";
import { APP_NAME, AUTHOR_NAME, PM_ACCELERATOR } from "../config.js";

export default function AboutPage() {
  return (
    <div className="page">
      <header className="page__head">
        <div>
          <h1>About {APP_NAME}</h1>
          <p className="muted">Built by <strong>{AUTHOR_NAME}</strong> for the PM Accelerator AI Engineer Intern technical assessment.</p>
        </div>
      </header>

      <section className="card pma">
        <h2>{PM_ACCELERATOR.name}</h2>
        <p>{PM_ACCELERATOR.description}</p>
        <a className="btn btn--primary btn--small" href={PM_ACCELERATOR.url} target="_blank" rel="noreferrer">
          Visit PM Accelerator <Icon name="external" size={14} />
        </a>
      </section>

      <div className="grid-2">
        <section className="card">
          <h2>What this app does</h2>
          <ul className="list">
            <li>Current weather for a city, landmark, postal code or GPS coordinates, with spelling correction and a “which place?” choice when a name is ambiguous.</li>
            <li>Your own location from the browser, or your approximate location from your IP address if you say no.</li>
            <li>An hourly strip, a 5-day forecast (10 on request), air quality and practical tips.</li>
            <li>What to eat: local dishes with photos, recipes and cooking videos, picked for the next 5 days' forecast.</li>
            <li>Every search is saved automatically as a record with its 5-day forecast (once per place and day). You can also add records for any date range since 1940, then view, edit, delete and export them (PDF, CSV, JSON, XML, Markdown).</li>
            <li>For each record: a temperature chart, a daily table and a map.</li>
            <li>A Database page showing the SQLite tables and rows exactly as stored, with changes since the last refresh highlighted.</li>
          </ul>
        </section>
        <section className="card">
          <h2>Data sources</h2>
          <ul className="list">
            <li><a href="https://open-meteo.com/" target="_blank" rel="noreferrer">Open-Meteo</a>: weather, forecasts, history and air quality (CC BY 4.0)</li>
            <li><a href="https://nominatim.openstreetmap.org/" target="_blank" rel="noreferrer">Nominatim / OpenStreetMap</a>: place search and maps</li>
            <li><a href="https://www.themealdb.com/" target="_blank" rel="noreferrer">TheMealDB</a>: recipes and dish photos</li>
            <li>YouTube: cooking video links for each dish</li>
            <li>ipwho.is: approximate location from IP</li>
          </ul>
          <p className="muted small">Backend: FastAPI + SQLite at {API_URL}. Frontend: React + Vite.</p>
        </section>
      </div>
    </div>
  );
}