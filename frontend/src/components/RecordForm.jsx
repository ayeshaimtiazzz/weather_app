// Create or edit a saved record. Checks the input before sending it, then
// shows the server's own errors (unknown place, bad dates, service down).
import { useState } from "react";
import Icon from "./Icons.jsx";
import { CandidatePicker, ErrorBox } from "./Feedback.jsx";
import { daysBetween, localISODate } from "../format.js";

const EARLIEST = "1940-01-01";
const MAX_DAYS = 366;

export function validateRecord(values, { requireLocation = true } = {}) {
  const errors = {};
  const latest = localISODate(15);
  const location = (values.location || "").trim();
  if (requireLocation && !location) errors.location = "Enter a place: city, landmark, postal code or 'lat,lon'.";
  if (location.length > 200) errors.location = "200 characters at most.";
  if (!values.start_date) errors.start_date = "Pick a start date.";
  if (!values.end_date) errors.end_date = "Pick an end date.";
  if (values.start_date && values.start_date < EARLIEST) errors.start_date = `Data starts on ${EARLIEST}.`;
  if (values.end_date && values.end_date > latest) errors.end_date = `Forecasts reach ${latest} at most.`;
  if (values.start_date && values.end_date) {
    if (values.end_date < values.start_date) errors.end_date = "The end date must be on or after the start date.";
    else if (daysBetween(values.start_date, values.end_date) > MAX_DAYS) {
      errors.end_date = `Pick ${MAX_DAYS} days or fewer.`;
    }
  }
  return errors;
}

export default function RecordForm({ initial, submitLabel, onSubmit, onCancel, busyLabel = "Saving…" }) {
  const [values, setValues] = useState(initial);
  const [errors, setErrors] = useState({});
  const [serverError, setServerError] = useState(null);
  const [candidates, setCandidates] = useState(null);
  const [busy, setBusy] = useState(false);

  const set = (field) => (event) => {
    setValues({ ...values, [field]: event.target.value });
    if (errors[field]) setErrors({ ...errors, [field]: undefined });
  };

  async function send(next) {
    const found = validateRecord(next);
    setErrors(found);
    if (Object.keys(found).length) return;
    setBusy(true);
    setServerError(null);
    setCandidates(null);
    try {
      await onSubmit({ ...next, location: next.location.trim() });
    } catch (error) {
      if (error.status === 409 && error.detail?.candidates) setCandidates(error.detail.candidates);
      else setServerError(error);
    } finally {
      setBusy(false);
    }
  }

  const days =
    values.start_date && values.end_date && values.end_date >= values.start_date
      ? daysBetween(values.start_date, values.end_date)
      : null;

  return (
    <form
      className="record-form"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        send(values);
      }}
    >
      <label className="field field--wide">
        <span>Location</span>
        <input
          type="text"
          value={values.location}
          onChange={set("location")}
          placeholder="e.g. Lahore, Eiffel Tower, 10001, USA or 31.55,74.34"
          maxLength={200}
          aria-invalid={Boolean(errors.location)}
        />
        {errors.location ? <small className="field-error">{errors.location}</small> : null}
      </label>
      <label className="field">
        <span>Start date</span>
        <input type="date" value={values.start_date} min={EARLIEST} max={localISODate(15)}
          onChange={set("start_date")} aria-invalid={Boolean(errors.start_date)} />
        {errors.start_date ? <small className="field-error">{errors.start_date}</small> : null}
      </label>
      <label className="field">
        <span>End date</span>
        <input type="date" value={values.end_date} min={values.start_date || EARLIEST} max={localISODate(15)}
          onChange={set("end_date")} aria-invalid={Boolean(errors.end_date)} />
        {errors.end_date ? <small className="field-error">{errors.end_date}</small> : null}
      </label>
      <label className="field">
        <span>Units</span>
        <select value={values.units} onChange={set("units")}>
          <option value="metric">Metric (°C)</option>
          <option value="imperial">Imperial (°F)</option>
        </select>
      </label>

      <div className="record-form__actions">
        <span className="muted small">
          {days ? `${days} day${days === 1 ? "" : "s"}. ` : ""}Past dates back to 1940, forecasts up to 15 days ahead.
        </span>
        {onCancel ? (
          <button type="button" className="btn btn--ghost" onClick={onCancel} disabled={busy}>Cancel</button>
        ) : null}
        <button type="submit" className="btn btn--primary" disabled={busy}>
          <Icon name="check" size={18} /> {busy ? busyLabel : submitLabel}
        </button>
      </div>

      {serverError ? <ErrorBox error={serverError} onRetry={() => send(values)} /> : null}
      {candidates ? (
        <CandidatePicker
          candidates={candidates}
          onCancel={() => setCandidates(null)}
          onPick={(c) => {
            const next = { ...values, location: `${c.latitude},${c.longitude}` };
            setValues(next);
            send(next);
          }}
        />
      ) : null}
    </form>
  );
}
