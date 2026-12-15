// Line icons (24x24, drawn with currentColor) for buttons and labels.

const PATHS = {
  search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM21 21l-4.3-4.3",
  pin: "M12 21s-7-6.2-7-11.5A7 7 0 0 1 19 9.5C19 14.8 12 21 12 21zM12 12a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z",
  locate: "M12 3v3M12 18v3M3 12h3M18 12h3M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10zM12 11a1 1 0 1 0 0 2 1 1 0 0 0 0-2z",
  today: "M7 17a4 4 0 0 1 .5-8A6 6 0 0 1 19 10a3.5 3.5 0 0 1-.5 7z",
  records: "M4 6h16M4 12h16M4 18h10",
  info: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 11v6M12 7.5v.5",
  trash: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v6M14 11v6",
  edit: "M4 20h4L19 9l-4-4L4 16zM13.5 6.5l4 4",
  download: "M12 4v11M7 10l5 5 5-5M5 20h14",
  droplet: "M12 3s6 6.6 6 11a6 6 0 0 1-12 0c0-4.4 6-11 6-11z",
  wind: "M3 9h11a3 3 0 1 0-3-3M3 15h15a3 3 0 1 1-3 3M3 12h8",
  gauge: "M12 21a9 9 0 1 1 9-9M12 12l4-4M3 12h2M12 3v2M19 12h2",
  sunrise: "M4 18h16M7 18a5 5 0 0 1 10 0M12 4v5M9 7l3-3 3 3M3 13l1.5 1M21 13l-1.5 1",
  sunset: "M4 18h16M7 18a5 5 0 0 1 10 0M12 9V4M9 6l3 3 3-3M3 13l1.5 1M21 13l-1.5 1",
  cloud: "M7 18a4 4 0 0 1 .5-8A6 6 0 0 1 19 11a3.5 3.5 0 0 1-.5 7z",
  sun: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4",
  umbrella: "M3 12a9 9 0 0 1 18 0zM12 12v7a2 2 0 0 1-4 0",
  leaf: "M5 19C5 10 11 5 20 4c0 9-5 15-13 15zM5 19l8-8",
  left: "M15 5l-7 7 7 7",
  right: "M9 5l7 7-7 7",
  down: "M6 9l6 6 6-6",
  map: "M9 4L3 6v14l6-2 6 2 6-2V4l-6 2zM9 4v14M15 6v14",
  play: "M8 5v14l11-7z",
  chef: "M7 14h10v6H7zM7 14a4 4 0 1 1 2-7.5A4 4 0 0 1 15 6.5 4 4 0 1 1 17 14",
  refresh: "M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7",
  alert: "M12 3l10 18H2zM12 10v5M12 18v.5",
  close: "M6 6l12 12M18 6L6 18",
  plus: "M12 5v14M5 12h14",
  external: "M14 4h6v6M20 4l-9 9M18 14v6H4V6h6",
  thermometer: "M10 14V5a2 2 0 1 1 4 0v9a4 4 0 1 1-4 0z",
  calendar: "M4 6h16v14H4zM4 10h16M8 3v5M16 3v5",
  flame: "M12 3s5 4.5 5 10a5 5 0 0 1-10 0c0-3 2-4.5 2-4.5S9 11 11 11c0-3.5 1-8 1-8z",
  snow: "M12 3v18M4.2 7.5l15.6 9M4.2 16.5l15.6-9",
  check: "M5 12l5 5 9-10",
  database: "M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3",
};

export default function Icon({ name, size = 20, className = "", title }) {
  return (
    <svg
      className={`icon ${className}`}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden={title ? undefined : "true"}
      role={title ? "img" : undefined}
    >
      {title ? <title>{title}</title> : null}
      <path d={PATHS[name] || PATHS.info} />
    </svg>
  );
}