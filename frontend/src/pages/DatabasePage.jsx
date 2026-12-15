// Live, read-only view of the SQLite database: every table, its structure
// and its rows exactly as stored. Rows added or changed since the last
// refresh are highlighted, so each CRUD action can be checked here.
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { ErrorBox, Spinner } from "../components/Feedback.jsx";
import Icon from "../components/Icons.jsx";

const PAGE_SIZE = 25;

// The last rows seen per table, kept outside the page so that after leaving
// (to create, edit or delete a record) and coming back, the changes show.
// Session storage also survives a reload; memory is the fallback.
const memory = new Map();
const snapshots = {
  get(key) {
    try {
      const saved = window.sessionStorage.getItem(`nimbus.db.${key}`);
      if (saved) return JSON.parse(saved);
    } catch {
      /* storage blocked */
    }
    return memory.get(key) || null;
  },
  set(key, value) {
    memory.set(key, value);
    try {
      window.sessionStorage.setItem(`nimbus.db.${key}`, JSON.stringify(value));
    } catch {
      /* storage full or blocked: memory still works */
    }
  },
};

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function Cell({ value }) {
  if (value === null || value === undefined) return <span className="db-null">NULL</span>;
  const text = String(value);
  return <span title={text.length > 40 ? text : undefined}>{text}</span>;
}

function Structure({ table }) {
  const fkFor = (column) => table.foreign_keys.find((f) => f.column === column);
  return (
    <div className="db-structure">
      <table className="dbgrid dbgrid--structure">
        <thead>
          <tr><th>Column</th><th>Type</th><th>Not null</th><th>Key</th></tr>
        </thead>
        <tbody>
          {table.columns.map((c) => {
            const fk = fkFor(c.name);
            return (
              <tr key={c.name}>
                <td className="mono">{c.name}</td>
                <td className="mono">{c.type || "—"}</td>
                <td>{c.not_null ? "yes" : ""}</td>
                <td>
                  {c.primary_key ? <span className="db-tag db-tag--pk">primary key</span> : null}
                  {fk ? (
                    <span className="db-tag db-tag--fk">
                      → {fk.references_table}.{fk.references_column}
                      {fk.on_delete && fk.on_delete !== "NO ACTION" ? ` (on delete ${fk.on_delete.toLowerCase()})` : ""}
                    </span>
                  ) : null}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="muted small">SQL that created this table:</p>
      <pre className="db-sql">{table.sql}</pre>
    </div>
  );
}

function TableCard({ table, version, filter, onClearFilter, onPickRecord, cardRef }) {
  const [offset, setOffset] = useState(0);
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const [marks, setMarks] = useState({ status: {}, deleted: { count: 0, keys: [] } });
  const [showStructure, setShowStructure] = useState(false);

  useEffect(() => setOffset(0), [filter?.value]);

  useEffect(() => {
    let alive = true;
    setState((s) => ({ ...s, loading: true }));
    api
      .dbRows(table.name, { limit: PAGE_SIZE, offset, ...(filter || {}) })
      .then((data) => {
        if (!alive) return;
        const keyIdx = data.primary_key.map((k) => data.columns.indexOf(k));
        const keyOf = (row) => keyIdx.map((i) => row[i]).join(" · ");
        const now = Object.fromEntries(data.rows.map((row) => [keyOf(row), JSON.stringify(row)]));

        // Compare with the last time this page of this table was shown
        const view = `${table.name}|${offset}|${filter?.value ?? ""}`;
        const before = snapshots.get(view);
        const status = {};
        let deleted = { count: 0, keys: [] };
        if (before) {
          for (const [key, json] of Object.entries(now)) {
            if (!(key in before.rows)) status[key] = "new";
            else if (before.rows[key] !== json) status[key] = "changed";
          }
          // A row can leave this page just because newer rows pushed it to
          // the next one, so count deletions from the totals instead
          const added = Object.values(status).filter((x) => x === "new").length;
          const count = Math.max(0, before.total + added - data.total);
          const gone = Object.keys(before.rows).filter((key) => !(key in now));
          deleted = { count, keys: gone.length === count ? gone : [] };
        }
        snapshots.set(view, { rows: now, total: data.total });
        setMarks({ status, deleted });
        setState({ data: { ...data, keyOf }, error: null, loading: false });
      })
      .catch((error) => alive && setState({ data: null, error, loading: false }));
    return () => {
      alive = false;
    };
  }, [table.name, offset, version, filter]);

  const { data } = state;
  const added = Object.values(marks.status).filter((s) => s === "new").length;
  const changed = Object.values(marks.status).filter((s) => s === "changed").length;
  const isRecords = table.name === "weather_records";

  return (
    <section className="card db-table" ref={cardRef} aria-labelledby={`t-${table.name}`}>
      <div className="card__head card__head--wrap">
        <h2 id={`t-${table.name}`} className="mono">
          {table.name} <span className="db-count">{table.row_count} row{table.row_count === 1 ? "" : "s"}</span>
        </h2>
        <button type="button" className="btn btn--ghost btn--small" onClick={() => setShowStructure(!showStructure)} aria-expanded={showStructure}>
          <Icon name="down" size={16} /> {showStructure ? "Hide" : "Show"} structure
        </button>
      </div>

      {showStructure ? <Structure table={table} /> : null}

      {filter ? (
        <p className="db-filter">
          Showing rows where <code>{filter.column} = {filter.value}</code>
          <button type="button" className="link-btn" onClick={onClearFilter}>Show all</button>
        </p>
      ) : null}

      {added || changed || marks.deleted.count ? (
        <p className="db-changes" role="status">
          Since the last refresh:
          {added ? <span className="db-tag db-tag--new">{added} added</span> : null}
          {changed ? <span className="db-tag db-tag--changed">{changed} changed</span> : null}
          {marks.deleted.count ? (
            <span className="db-tag db-tag--removed">
              {marks.deleted.count} deleted
              {marks.deleted.keys.length ? ` (${data?.primary_key.join(", ")} ${marks.deleted.keys.join(", ")})` : ""}
            </span>
          ) : null}
        </p>
      ) : null}

      {state.error ? <ErrorBox error={state.error} compact /> : null}
      {state.loading && !data ? <Spinner label="Reading rows…" /> : null}

      {data && data.rows.length === 0 ? (
        <p className="muted">This table is empty.{isRecords ? " Search for a place on the Today page to add a row." : ""}</p>
      ) : null}

      {data && data.rows.length > 0 ? (
        <div className="table-wrap db-scroll">
          <table className="dbgrid">
            <thead>
              <tr>
                {data.columns.map((name) => {
                  const column = table.columns.find((c) => c.name === name);
                  return (
                    <th key={name}>
                      <span className="mono">{name}</span>
                      <small>{column?.type}{column?.primary_key ? " · PK" : ""}</small>
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody>
              {data.rows.map((row) => {
                const key = data.keyOf(row);
                return (
                  <tr key={key} className={marks.status[key] ? `is-${marks.status[key]}` : ""}>
                    {row.map((value, i) => (
                      <td key={data.columns[i]} className={typeof value === "number" ? "num" : ""}>
                        {isRecords && data.columns[i] === "id" ? (
                          <button type="button" className="link-btn mono" onClick={() => onPickRecord(value)} title="Show this record's days">
                            {value}
                          </button>
                        ) : (
                          <Cell value={value} />
                        )}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : null}

      {data && data.total > PAGE_SIZE ? (
        <nav className="pager" aria-label={`${table.name} pages`}>
          <button type="button" className="btn btn--small btn--ghost" disabled={offset === 0} onClick={() => setOffset(offset - PAGE_SIZE)}>
            <Icon name="left" size={16} /> Previous
          </button>
          <span className="muted small">
            {offset + 1}–{Math.min(offset + PAGE_SIZE, data.total)} of {data.total}
          </span>
          <button type="button" className="btn btn--small btn--ghost" disabled={offset + PAGE_SIZE >= data.total} onClick={() => setOffset(offset + PAGE_SIZE)}>
            Next <Icon name="right" size={16} />
          </button>
        </nav>
      ) : null}
      {isRecords && data?.rows.length ? (
        <p className="muted small">Click an <code>id</code> to see that record's rows in daily_temperatures.</p>
      ) : null}
    </section>
  );
}

export default function DatabasePage() {
  const [info, setInfo] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);
  const [version, setVersion] = useState(0);
  const [refreshedAt, setRefreshedAt] = useState(null);
  const [dayFilter, setDayFilter] = useState(null);
  const daysCard = useRef(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setInfo(await api.dbTables());
      setVersion((v) => v + 1);
      setRefreshedAt(new Date());
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
    // Coming back from another tab or window: show the latest rows
    window.addEventListener("focus", refresh);
    return () => window.removeEventListener("focus", refresh);
  }, [refresh]);

  function pickRecord(id) {
    setDayFilter({ column: "record_id", value: String(id) });
    daysCard.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  return (
    <div className="page">
      <header className="page__head">
        <div>
          <h1>Database</h1>
          <p className="muted">
            A live, read-only view of the SQLite database behind the app: every table and row exactly as stored.
          </p>
        </div>
        <button type="button" className="btn btn--primary" onClick={refresh} disabled={loading}>
          <Icon name="refresh" size={18} /> {loading ? "Refreshing…" : "Refresh"}
        </button>
      </header>

      {error ? <ErrorBox error={error} onRetry={refresh} /> : null}
      {!info && loading ? <Spinner label="Opening the database…" /> : null}

      {info ? (
        <>
          <section className="card db-info">
            <dl>
              <div><dt>Engine</dt><dd>{info.engine} {info.version}</dd></div>
              <div><dt>Tables</dt><dd>{info.tables.length}</dd></div>
              <div><dt>Size</dt><dd>{formatBytes(info.size_bytes)}</dd></div>
              <div><dt>Refreshed</dt><dd>{refreshedAt?.toLocaleTimeString("en-GB")}</dd></div>
            </dl>
            <p className="db-path">
              <Icon name="database" size={16} /> File: <code>{info.file}</code>
            </p>
          </section>

          <details className="card db-guide">
            <summary>How to check Create, Read, Update and Delete here</summary>
            <ol>
              <li><strong>Create:</strong> search for a place on <a href="#/">Today</a>, or add one in <a href="#/records">Saved records</a>. Come back: a new <code>weather_records</code> row is highlighted green, with one <code>daily_temperatures</code> row per day.</li>
              <li><strong>Read:</strong> the rows below are read straight from the file shown above.</li>
              <li><strong>Update:</strong> edit a record (for example its units or dates). Its row turns amber and <code>updated_at</code> changes; its days are replaced.</li>
              <li><strong>Delete:</strong> delete a record. It is listed as deleted, and all of its days disappear too (<code>ON DELETE CASCADE</code>).</li>
            </ol>
            <p className="muted small">
              The page refreshes when you come back to it. You can also open the file in DB Browser for SQLite or the VS Code “SQLite Viewer” extension.
            </p>
          </details>

          {/* Main tables first, then the tables that point to them */}
          {[...info.tables]
            .sort((a, b) => a.foreign_keys.length - b.foreign_keys.length || a.name.localeCompare(b.name))
            .map((table) => (
            <TableCard
              key={table.name}
              table={table}
              version={version}
              cardRef={table.name === "daily_temperatures" ? daysCard : undefined}
              filter={table.name === "daily_temperatures" ? dayFilter : null}
              onClearFilter={() => setDayFilter(null)}
              onPickRecord={pickRecord}
            />
          ))}
        </>
      ) : null}
    </div>
  );
}