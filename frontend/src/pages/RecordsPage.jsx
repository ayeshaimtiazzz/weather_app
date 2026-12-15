// Saved records: create, list (paged), select, export, delete.
import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { navigate } from "../router.js";
import RecordForm from "../components/RecordForm.jsx";
import ExportButtons from "../components/ExportButtons.jsx";
import { ErrorBox, Spinner } from "../components/Feedback.jsx";
import Icon from "../components/Icons.jsx";
import { daysBetween, localISODate, mediumDate } from "../format.js";

const PAGE_SIZE = 10;

export default function RecordsPage({ units }) {
  const [page, setPage] = useState(0);
  const [list, setList] = useState({ total: 0, records: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [selected, setSelected] = useState([]);
  const [confirming, setConfirming] = useState(null);
  const [deleteError, setDeleteError] = useState(null);
  const [showForm, setShowForm] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setList(await api.listRecords(PAGE_SIZE, page * PAGE_SIZE));
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, [page]);

  useEffect(() => {
    load();
  }, [load]);

  async function create(values) {
    const record = await api.createRecord(values);
    navigate(`/records/${record.id}`);
  }

  async function remove(id) {
    setDeleteError(null);
    try {
      await api.deleteRecord(id);
      setSelected((ids) => ids.filter((x) => x !== id));
      setConfirming(null);
      // Step back a page if this was the last row on it
      if (list.records.length === 1 && page > 0) setPage(page - 1);
      else load();
    } catch (err) {
      setDeleteError(err);
      setConfirming(null);
    }
  }

  const toggle = (id) =>
    setSelected((ids) => (ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]));
  const allOnPage = list.records.length > 0 && list.records.every((r) => selected.includes(r.id));
  const togglePage = () =>
    setSelected((ids) =>
      allOnPage
        ? ids.filter((id) => !list.records.some((r) => r.id === id))
        : [...new Set([...ids, ...list.records.map((r) => r.id)])],
    );

  const first = list.total === 0 ? 0 : page * PAGE_SIZE + 1;
  const last = Math.min((page + 1) * PAGE_SIZE, list.total);

  return (
    <div className="page">
      <header className="page__head">
        <div>
          <h1>Saved records</h1>
          <p className="muted">
            Every place you search is saved here automatically with its 5-day forecast.
            Use New record for any other date range, back to 1940.
          </p>
        </div>
        <button type="button" className="btn btn--primary" onClick={() => setShowForm(!showForm)} aria-expanded={showForm}>
          <Icon name={showForm ? "close" : "plus"} size={18} /> {showForm ? "Close" : "New record"}
        </button>
      </header>

      {showForm ? (
        <section className="card" aria-labelledby="new-title">
          <h2 id="new-title">New temperature record</h2>
          <RecordForm
            initial={{ location: "", start_date: localISODate(-6), end_date: localISODate(0), units }}
            submitLabel="Save record"
            busyLabel="Fetching temperatures…"
            onSubmit={create}
            onCancel={() => setShowForm(false)}
          />
        </section>
      ) : null}

      <section className="card">
        <div className="card__head card__head--wrap">
          <h2>{list.total} record{list.total === 1 ? "" : "s"}</h2>
          <ExportButtons
            label={selected.length ? `Export ${selected.length} selected` : "Export all"}
            hrefFor={(fmt) => api.exportUrl(fmt, selected)}
            disabled={list.total === 0}
          />
        </div>

        {error ? <ErrorBox error={error} onRetry={load} /> : null}
        {deleteError ? <ErrorBox error={deleteError} compact /> : null}
        {loading && list.records.length === 0 ? <Spinner /> : null}

        {!loading && !error && list.total === 0 ? (
          <div className="empty">
            <Icon name="records" size={36} />
            <p>No records yet. Search for a place on the Today page and it appears here, or add one for any dates.</p>
            <button type="button" className="btn btn--primary" onClick={() => setShowForm(true)}>
              <Icon name="plus" size={18} /> New record
            </button>
          </div>
        ) : null}

        {list.records.length > 0 ? (
          <table className="records">
            <thead>
              <tr>
                <th className="records__check">
                  <input type="checkbox" checked={allOnPage} onChange={togglePage} aria-label="Select all on this page" />
                </th>
                <th>Location</th>
                <th>Dates</th>
                <th>Units</th>
                <th>Saved</th>
                <th aria-label="Actions" />
              </tr>
            </thead>
            <tbody>
              {list.records.map((r) => (
                <tr key={r.id} className={selected.includes(r.id) ? "is-selected" : ""}>
                  <td className="records__check">
                    <input type="checkbox" checked={selected.includes(r.id)} onChange={() => toggle(r.id)} aria-label={`Select record ${r.id}`} />
                  </td>
                  <td data-label="Location">
                    <a href={`#/records/${r.id}`} className="records__place">
                      {r.location_name}{r.country && r.country !== "Unknown" ? `, ${r.country}` : ""}
                    </a>
                    <small className="muted">Searched: {r.location_input}</small>
                  </td>
                  <td data-label="Dates">
                    {mediumDate(r.start_date)} – {mediumDate(r.end_date)}
                    <small className="muted">{daysBetween(r.start_date, r.end_date)} days</small>
                  </td>
                  <td data-label="Units">{r.units === "imperial" ? "°F" : "°C"}</td>
                  <td data-label="Saved">{mediumDate(r.created_at)}</td>
                  <td className="records__actions">
                    <button
                      type="button"
                      className="btn btn--small btn--ghost"
                      onClick={() => navigate(`/records/${r.id}`)}
                    >
                      View
                    </button>
                    {confirming === r.id ? (
                      <>
                        <button type="button" className="btn btn--small btn--danger" onClick={() => remove(r.id)}>Delete?</button>
                        <button type="button" className="btn btn--small btn--ghost" onClick={() => setConfirming(null)}>Keep</button>
                      </>
                    ) : (
                      <button type="button" className="btn btn--small btn--ghost btn--danger-text" onClick={() => setConfirming(r.id)} aria-label={`Delete record ${r.id}`}>
                        <Icon name="trash" size={16} /> Delete
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : null}

        {list.total > PAGE_SIZE ? (
          <nav className="pager" aria-label="Pages">
            <button type="button" className="btn btn--small btn--ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>
              <Icon name="left" size={16} /> Previous
            </button>
            <span className="muted small">{first}–{last} of {list.total}</span>
            <button type="button" className="btn btn--small btn--ghost" disabled={last >= list.total} onClick={() => setPage(page + 1)}>
              Next <Icon name="right" size={16} />
            </button>
          </nav>
        ) : null}
      </section>
    </div>
  );
}