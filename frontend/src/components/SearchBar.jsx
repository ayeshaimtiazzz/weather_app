// Location search with suggestions, plus a "use my location" button.
import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import Icon from "./Icons.jsx";

const HAS_DIGIT = /\d/;

export default function SearchBar({ value, onSearch, onLocate, busy, locating }) {
  const [text, setText] = useState(value || "");
  const [suggestions, setSuggestions] = useState([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [inputError, setInputError] = useState("");
  const boxRef = useRef(null);
  const latest = useRef(0);

  useEffect(() => setText(value || ""), [value]);

  // Suggestions for place names only: postal codes and coordinates are exact
  useEffect(() => {
    const query = text.trim();
    if (query.length < 3 || HAS_DIGIT.test(query)) {
      setSuggestions([]);
      return undefined;
    }
    const id = ++latest.current;
    const timer = setTimeout(async () => {
      try {
        const result = await api.searchLocations(query, 5);
        if (id === latest.current) setSuggestions(result.locations || []);
      } catch {
        if (id === latest.current) setSuggestions([]); // search box stays usable
      }
    }, 350);
    return () => clearTimeout(timer);
  }, [text]);

  useEffect(() => {
    const close = (event) => {
      if (boxRef.current && !boxRef.current.contains(event.target)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  function submit(query) {
    const clean = query.trim();
    if (!clean) {
      setInputError("Type a city, landmark, postal code or coordinates.");
      return;
    }
    if (clean.length > 200) {
      setInputError("That is too long for a location (200 characters at most).");
      return;
    }
    setInputError("");
    setOpen(false);
    setActive(-1);
    onSearch(clean);
  }

  function pick(location) {
    setText(location.display_name);
    submit(location.display_name);
  }

  function onKeyDown(event) {
    if (!open || suggestions.length === 0) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive((i) => (i + 1) % suggestions.length);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((i) => (i <= 0 ? suggestions.length - 1 : i - 1));
    } else if (event.key === "Enter" && active >= 0) {
      event.preventDefault();
      pick(suggestions[active]);
    } else if (event.key === "Escape") {
      setOpen(false);
    }
  }

  const showList = open && suggestions.length > 0;

  return (
    <div className="search" ref={boxRef}>
      <form
        className="search__form"
        role="search"
        onSubmit={(event) => {
          event.preventDefault();
          submit(text);
        }}
      >
        <div className={`search__field ${inputError ? "search__field--error" : ""}`}>
          <Icon name="search" size={20} />
          <input
            type="text"
            value={text}
            placeholder="City, landmark, postal code (44000, Pakistan) or 33.68,73.04"
            aria-label="Location"
            aria-autocomplete="list"
            aria-expanded={showList}
            aria-invalid={Boolean(inputError)}
            maxLength={200}
            onChange={(event) => {
              setText(event.target.value);
              setOpen(true);
              setActive(-1);
              if (inputError) setInputError("");
            }}
            onFocus={() => setOpen(true)}
            onKeyDown={onKeyDown}
          />
          <button type="submit" className="btn btn--primary" disabled={busy}>
            {busy ? "Searching…" : "Search"}
          </button>
        </div>
        <button
          type="button"
          className="btn btn--pill"
          onClick={onLocate}
          disabled={locating}
          title="Use my current location"
        >
          <Icon name="locate" size={18} />
          <span>{locating ? "Locating…" : "My location"}</span>
        </button>
      </form>
      {inputError ? <p className="field-error">{inputError}</p> : null}
      {showList ? (
        <ul className="search__list" role="listbox">
          {suggestions.map((s, i) => (
            <li key={`${s.latitude},${s.longitude}`} role="option" aria-selected={i === active}>
              <button
                type="button"
                className={`search__option ${i === active ? "is-active" : ""}`}
                onMouseDown={(event) => event.preventDefault()}
                onClick={() => pick(s)}
              >
                <Icon name="pin" size={16} />
                <span>{s.display_name}</span>
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
