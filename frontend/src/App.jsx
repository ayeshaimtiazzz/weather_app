import { matchRoute, useRoute } from "./router.js";
import { useStoredState } from "./format.js";
import Icon from "./components/Icons.jsx";
import WeatherPage from "./pages/WeatherPage.jsx";
import RecordsPage from "./pages/RecordsPage.jsx";
import RecordDetailPage from "./pages/RecordDetailPage.jsx";
import AboutPage from "./pages/AboutPage.jsx";
import DatabasePage from "./pages/DatabasePage.jsx";
import { APP_NAME, AUTHOR_NAME, PM_ACCELERATOR } from "./config.js";

const NAV = [
  { to: "/", label: "Today", icon: "today", pages: ["weather"] },
  { to: "/records", label: "Saved records", icon: "records", pages: ["records", "record"] },
  { to: "/database", label: "Database", icon: "database", pages: ["database"] },
  { to: "/about", label: "About", icon: "info", pages: ["about"] },
];

function Logo() {
  // First word on line one, the rest on line two (one line on small screens)
  const [first, ...rest] = APP_NAME.split(" ");
  return (
    <a href="#/" className="logo" aria-label={`${APP_NAME} home`}>
      <svg width="40" height="40" viewBox="0 0 64 64" aria-hidden="true">
        <rect width="64" height="64" rx="14" fill="#1d2045" />
        <circle cx="26" cy="26" r="11" fill="#FDB813" />
        <g fill="#fff">
          <circle cx="28" cy="40" r="9" /><circle cx="39" cy="34" r="12" /><circle cx="48" cy="42" r="8" />
          <rect x="20" y="40" width="34" height="10" rx="5" />
        </g>
      </svg>
      <span>
        {first}
        {rest.length ? <>{" "}<br />{rest.join(" ")}</> : null}
      </span>
    </a>
  );
}

export default function App() {
  const route = matchRoute(useRoute());
  const [units, setUnits] = useStoredState("nimbus.units", "metric");

  let page;
  switch (route.page) {
    case "weather": page = <WeatherPage units={units} />; break;
    case "records": page = <RecordsPage units={units} />; break;
    case "record": page = <RecordDetailPage key={route.id} id={route.id} />; break;
    case "about": page = <AboutPage />; break;
    case "database": page = <DatabasePage />; break;
    default:
      page = (
        <div className="page">
          <h1>Page not found</h1>
          <a href="#/" className="btn btn--primary">Back to today's weather</a>
        </div>
      );
  }

  return (
    <div className="app">
      <aside className="sidebar">
        <Logo />
        <nav className="nav" aria-label="Main">
          <p className="nav__title">Menu</p>
          {NAV.map((item) => (
            <a
              key={item.to}
              href={`#${item.to}`}
              className={`nav__link ${item.pages.includes(route.page) ? "is-active" : ""}`}
              aria-current={item.pages.includes(route.page) ? "page" : undefined}
            >
              <Icon name={item.icon} size={22} />
              <span>{item.label}</span>
            </a>
          ))}
        </nav>
        <div className="units" role="group" aria-label="Units">
          <p className="nav__title">Units</p>
          <div className="segmented">
            <button type="button" className={units === "metric" ? "is-active" : ""} onClick={() => setUnits("metric")} aria-pressed={units === "metric"}>°C</button>
            <button type="button" className={units === "imperial" ? "is-active" : ""} onClick={() => setUnits("imperial")} aria-pressed={units === "imperial"}>°F</button>
          </div>
        </div>
        <p className="sidebar__author">
          Built by <strong>{AUTHOR_NAME}</strong>
          <br />for <a href="#/about">{PM_ACCELERATOR.name}</a>
        </p>
      </aside>

      <main className="main" id="main">
        {page}
        <footer className="footer">
          <span>{APP_NAME} · Built by {AUTHOR_NAME}</span>
          <span>
            {PM_ACCELERATOR.name}: {PM_ACCELERATOR.tagline}{" "}
            <a href="#/about">Read more</a>
          </span>
        </footer>
      </main>
    </div>
  );
}