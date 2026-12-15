// One saved record: chart, table, edit, delete, export, and the extras.
import { useEffect, useState } from "react";
import { api } from "../api.js";
import { navigate } from "../router.js";
import RecordForm from "../components/RecordForm.jsx";
import ExportButtons from "../components/ExportButtons.jsx";
import TempChart from "../components/TempChart.jsx";
import { MapSection } from "../components/Extras.jsx";
import { ErrorBox, Notice, Spinner } from "../components/Feedback.jsx";
import Icon from "../components/Icons.jsx";
import { UNIT_LABELS, mediumDate, num } from "../format.js";

function stats(temps) {
  const lows = temps.map((t) => t.temp_min).filter((v) => v !== null);
  const highs = temps.map((t) => t.temp_max).filter((v) => v !== null);
  const means = temps.map((t) => t.temp_mean).filter((v) => v !== null);
  return {
    lowest: lows.length ? Math.min(...lows) : null,
    highest: highs.length ? Math.max(...highs) : null,
    average: means.length ? means.reduce((a, b) => a + b, 0) / means.length : null,
  };
}

export default function RecordDetailPage({ id }) {
  const [record, setRecord] = useState(null);
  const [error, setError] = useState(null);
  const [editing, setEditing] = useState(false);
  const [saved, setSaved] = useState("");
  const [version, setVersion] = useState(0);   // reloads extras after an edit
  const [showTable, setShowTable] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleteError, setDeleteError] = useState(null);

  const load = () => {
    setError(null);
    api.getRecord(id).then(setRecord).catch(setError);
  };
  useEffect(load, [id]);

  async function save(values) {
    // PATCH only what changed
    const changes = {};
    if (values.location !== record.location_input) changes.location = values.location;
    for (const field of ["start_date", "end_date", "units"]) {
      if (values[field] !== record[field]) changes[field] = values[field];
    }
    if (Object.keys(changes).length === 0) {
      setEditing(false);
      return;
    }
    const updated = await api.updateRecord(id, changes);
    setRecord(updated);
    setEditing(false);
    setVersion((v) => v + 1);
    setSaved("Record updated with fresh temperatures.");
  }

  async function remove() {
    try {
      await api.deleteRecord(id);
      navigate("/records");
    } catch (err) {
      setDeleteError(err);
      setConfirmDelete(false);
    }
  }

  if (error) {
    return (
      <div className="page">
        <a href="#/records" className="back"><Icon name="left" size={16} /> All records</a>
        <ErrorBox error={error} onRetry={error.status === 404 ? undefined : load} />
      </div>
    );
  }
  if (!record) return <div className="page"><Spinner label="Loading record…" /></div>;

  const labels = UNIT_LABELS[record.units];
  const s = stats(record.temperatures);

  return (
    <div className="page">
      <a href="#/records" className="back"><Icon name="left" size={16} /> All records</a>

      <header className="page__head">
        <div>
          <h1>
            {record.location_name}
            {record.country && record.country !== "Unknown" ? `, ${record.country}` : ""}
          </h1>
          <p className="muted">{record.display_name}</p>
          <div className="chips chips--static">
            <span className="chip"><Icon name="calendar" size={16} /> {mediumDate(record.start_date)} – {mediumDate(record.end_date)}</span>
            <span className="chip"><Icon name="pin" size={16} /> {num(record.latitude, 3)}, {num(record.longitude, 3)}</span>
            <span className="chip">{record.units === "imperial" ? "Imperial (°F)" : "Metric (°C)"}</span>
            <span className="chip">Searched: “{record.location_input}”</span>
          </div>
        </div>
        <div className="page__actions">
          <button type="button" className="btn btn--ghost" onClick={() => setEditing(!editing)} aria-expanded={editing}>
            <Icon name="edit" size={18} /> {editing ? "Close" : "Edit"}
          </button>
          {confirmDelete ? (
            <>
              <button type="button" className="btn btn--danger" onClick={remove}>Delete for good?</button>
              <button type="button" className="btn btn--ghost" onClick={() => setConfirmDelete(false)}>Keep</button>
            </>
          ) : (
            <button type="button" className="btn btn--ghost btn--danger-text" onClick={() => setConfirmDelete(true)}>
              <Icon name="trash" size={18} /> Delete
            </button>
          )}
        </div>
      </header>

      {saved ? <Notice onClose={() => setSaved("")}>{saved}</Notice> : null}
      {deleteError ? <ErrorBox error={deleteError} compact /> : null}

      {editing ? (
        <section className="card">
          <h2>Edit record</h2>
          <p className="muted small">Changing the place, dates or units fetches the temperatures again.</p>
          <RecordForm
            initial={{
              location: record.location_input,
              start_date: record.start_date,
              end_date: record.end_date,
              units: record.units,
            }}
            submitLabel="Save changes"
            busyLabel="Updating…"
            onSubmit={save}
            onCancel={() => setEditing(false)}
          />
        </section>
      ) : null}

      <section className="card">
        <div className="card__head card__head--wrap">
          <h2>Temperatures</h2>
          <ExportButtons hrefFor={(fmt) => api.recordExportUrl(id, fmt)} />
        </div>
        <div className="stats">
          <div><span className="muted small">Lowest</span><strong>{num(s.lowest, 1)}{labels.temp}</strong></div>
          <div><span className="muted small">Highest</span><strong>{num(s.highest, 1)}{labels.temp}</strong></div>
          <div><span className="muted small">Average</span><strong>{num(s.average, 1)}{labels.temp}</strong></div>
          <div><span className="muted small">Days</span><strong>{record.temperatures.length}</strong></div>
        </div>
        <TempChart temperatures={record.temperatures} unit={labels.temp} />
        <button type="button" className="btn btn--ghost btn--small" onClick={() => setShowTable(!showTable)} aria-expanded={showTable}>
          <Icon name="down" size={16} /> {showTable ? "Hide" : "Show"} daily table
        </button>
        {showTable ? (
          <div className="table-wrap">
            <table className="days">
              <thead>
                <tr><th>Date</th><th>Min</th><th>Max</th><th>Mean</th></tr>
              </thead>
              <tbody>
                {record.temperatures.map((t) => (
                  <tr key={t.date}>
                    <td>{mediumDate(t.date)}</td>
                    <td>{num(t.temp_min, 1)}{labels.temp}</td>
                    <td>{num(t.temp_max, 1)}{labels.temp}</td>
                    <td>{num(t.temp_mean, 1)}{labels.temp}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </section>

      <section className="card" aria-labelledby="map-title">
        <h2 id="map-title">Map</h2>
        <MapSection recordId={id} version={version} />
      </section>
    </div>
  );
}