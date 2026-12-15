// Download links for the backend's /export endpoints.
import Icon from "./Icons.jsx";

const FORMATS = [
  { id: "pdf", label: "PDF" },
  { id: "csv", label: "CSV" },
  { id: "json", label: "JSON" },
  { id: "xml", label: "XML" },
  { id: "md", label: "Markdown" },
];

export default function ExportButtons({ hrefFor, label = "Export", disabled = false }) {
  return (
    <div className="export" role="group" aria-label={label}>
      <span className="export__label">
        <Icon name="download" size={18} /> {label}
      </span>
      {FORMATS.map((f) =>
        disabled ? (
          <span key={f.id} className="btn btn--small btn--ghost is-disabled">{f.label}</span>
        ) : (
          <a key={f.id} className="btn btn--small btn--ghost" href={hrefFor(f.id)} download>
            {f.label}
          </a>
        ),
      )}
    </div>
  );
}
