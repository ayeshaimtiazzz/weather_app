// Error messages, notices, loading states and the "which place?" picker.
import Icon from "./Icons.jsx";

// Turn an ApiError into a title, a message and a hint the user can act on.
export function describeError(error) {
  if (!error) return null;
  if (error.kind === "network") {
    return {
      title: "Can't reach the server",
      message: error.message,
      hint: "Start the backend with: python -m uvicorn server:app --reload",
      code: true,
      retry: true,
    };
  }
  if (error.kind === "timeout") {
    return { title: "That took too long", message: error.message, retry: true };
  }
  switch (error.status) {
    case 404:
      return {
        title: "Not found",
        message: error.message,
        hint: "Try a city, a landmark, 'postal code, country' (e.g. 44000, Pakistan) or 'latitude,longitude'.",
      };
    case 400:
    case 422:
      return { title: "Please check your input", message: error.message };
    case 409:
      return { title: "Which place did you mean?", message: error.message };
    case 502:
      return {
        title: "An outside service is not responding",
        message: "We couldn't get data from an outside service (weather, places or recipes). This is usually temporary.",
        technical: error.message,
        retry: true,
      };
    default:
      return { title: "Something went wrong", message: error.message, retry: true };
  }
}

export function ErrorBox({ error, onRetry, compact = false }) {
  const info = describeError(error);
  if (!info) return null;
  return (
    <div className={`notice notice--error ${compact ? "notice--compact" : ""}`} role="alert">
      <Icon name="alert" size={compact ? 18 : 22} />
      <div className="notice__body">
        <strong>{info.title}</strong>
        <p>{info.message}</p>
        {info.hint && !compact ? <p className={`notice__hint ${info.code ? "is-code" : ""}`}>{info.hint}</p> : null}
        {info.technical && !compact ? <p className="notice__tech">Details: {info.technical}</p> : null}
      </div>
      {info.retry && onRetry ? (
        <button type="button" className="btn btn--ghost btn--small" onClick={onRetry}>
          <Icon name="refresh" size={16} /> Try again
        </button>
      ) : null}
    </div>
  );
}

export function Notice({ children, tone = "info", onClose }) {
  return (
    <div className={`notice notice--${tone}`} role="status">
      <Icon name={tone === "warn" ? "alert" : "info"} size={20} />
      <div className="notice__body">{children}</div>
      {onClose ? (
        <button type="button" className="icon-btn" onClick={onClose} aria-label="Dismiss">
          <Icon name="close" size={16} />
        </button>
      ) : null}
    </div>
  );
}

export function Spinner({ label = "Loading…" }) {
  return (
    <div className="spinner" role="status">
      <span className="spinner__dot" />
      <span>{label}</span>
    </div>
  );
}

export function CandidatePicker({ candidates, onPick, onCancel }) {
  return (
    <div className="card candidates">
      <div className="card__head">
        <h2>Which place did you mean?</h2>
        {onCancel ? (
          <button type="button" className="icon-btn" onClick={onCancel} aria-label="Cancel">
            <Icon name="close" size={18} />
          </button>
        ) : null}
      </div>
      <p className="muted">Several places match. Pick one so we show the right weather.</p>
      <ul className="candidates__list">
        {candidates.map((c) => (
          <li key={`${c.latitude},${c.longitude}`}>
            <button type="button" className="candidates__item" onClick={() => onPick(c)}>
              <Icon name="pin" size={18} />
              <span>
                <strong>{c.name}</strong>
                <small>{c.display_name}</small>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

