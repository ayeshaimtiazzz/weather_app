// Today: search, current weather, hourly strip, 5/10-day forecast, details.
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import SearchBar from "../components/SearchBar.jsx";
import CurrentCard from "../components/CurrentCard.jsx";
import HourlyStrip from "../components/HourlyStrip.jsx";
import DailyForecast from "../components/DailyForecast.jsx";
import { AirQualityCard, DetailsGrid, TipsCard, buildTips } from "../components/WeatherDetails.jsx";
import { CandidatePicker, ErrorBox, Notice, Spinner } from "../components/Feedback.jsx";
import { FoodCard } from "../components/Extras.jsx";
import Icon from "../components/Icons.jsx";
import { UNIT_LABELS, deg, longDay, useStoredState } from "../format.js";

const EXAMPLES = [
  { label: "Islamabad", query: "Islamabad" },
  { label: "Eiffel Tower", query: "Eiffel Tower" },
  { label: "44000, Pakistan", query: "44000, Pakistan" },
  { label: "10001, USA", query: "10001, USA" },
  { label: "51.5072,-0.1276", query: "51.5072,-0.1276" },
  { label: "Lahor (typo)", query: "lahor" },
];

function SavedStatus({ saved, onRetry }) {
  if (saved.status === "idle") return null;
  if (saved.status === "saving") {
    return <p className="saved-status">Saving to your records…</p>;
  }
  if (saved.status === "error") {
    return (
      <p className="saved-status saved-status--error">
        <Icon name="alert" size={16} /> Couldn't save this search to your records: {saved.error.message}{" "}
        <button type="button" className="link-btn" onClick={onRetry}>Try again</button>
      </p>
    );
  }
  return (
    <p className="saved-status saved-status--ok">
      <Icon name="check" size={16} />
      {saved.status === "created" ? "Saved to your records" : "Updated in your records"}
      {" "}(next 5 days) ·{" "}
      <a href={`#/records/${saved.record.id}`}>View record</a>
    </p>
  );
}

export default function WeatherPage({ units }) {
  const [location, setLocation] = useStoredState("nimbus.location", "");
  const [weather, setWeather] = useState(null);       // { current, forecast, nextHours }
  const [air, setAir] = useState({ data: null, error: null });
  const [loading, setLoading] = useState(false);
  const [locating, setLocating] = useState(false);
  const [error, setError] = useState(null);
  const [forecastError, setForecastError] = useState(null);
  const [candidates, setCandidates] = useState(null);
  const [notice, setNotice] = useState("");
  const [shownDays, setShownDays] = useState(5);
  const [selectedDay, setSelectedDay] = useState(0);
  const [dayHours, setDayHours] = useState({ hours: null, error: null, loading: false });
  const [food, setFood] = useState({ data: null, error: null, loading: false });
  const [saved, setSaved] = useState({ status: "idle", record: null, error: null });
  const requestId = useRef(0);

  // Dishes load after the weather, so the forecast never waits for recipes
  const loadFood = useCallback(
    async (query, id) => {
      setFood({ data: null, error: null, loading: true });
      try {
        const data = await api.food(query, units, 6, 5);
        if (id === requestId.current) setFood({ data, error: null, loading: false });
      } catch (err) {
        if (id === requestId.current) setFood({ data: null, error: err, loading: false });
      }
    },
    [units],
  );

  // Every search is kept in Saved records (once per place and day)
  const saveSearch = useCallback(
    async (query, id) => {
      setSaved({ status: "saving", record: null, error: null });
      try {
        const result = await api.saveSearch(query, units, 5);
        if (id === requestId.current) {
          setSaved({ status: result.created ? "created" : "updated", record: result.record, error: null });
        }
      } catch (err) {
        if (id === requestId.current) setSaved({ status: "error", record: null, error: err });
      }
    },
    [units],
  );

  const load = useCallback(
    async (query) => {
      const id = ++requestId.current;
      const isLatest = () => id === requestId.current;
      setLoading(true);
      setError(null);
      setCandidates(null);
      setForecastError(null);
      setSelectedDay(0);
      setDayHours({ hours: null, error: null, loading: false });

      const [currentResult, forecastResult, airResult] = await Promise.allSettled([
        api.current(query, units),
        api.forecast(query, units, 10),
        api.airQuality(query),
      ]);
      if (!isLatest()) return;

      // Current weather is required; the other parts may fail on their own
      if (currentResult.status === "rejected") {
        setError(currentResult.reason);
        setLoading(false);
        return;
      }
      const current = currentResult.value;
      if (current.status === "ambiguous") {
        setCandidates(current.candidates);
        setLoading(false);
        return;
      }

      let forecast = null;
      let nextHours = null;
      if (forecastResult.status === "fulfilled" && forecastResult.value.daily) {
        forecast = forecastResult.value;
        nextHours = forecast.hourly;
        // The "next 24 hours" run past midnight, so add tomorrow's hours too
        if (forecast.daily.length > 1) {
          try {
            const tomorrow = await api.forecast(query, units, 10, forecast.daily[1].date);
            nextHours = [...forecast.hourly, ...tomorrow.hourly];
          } catch {
            /* keep today's hours only */
          }
        }
      } else if (forecastResult.status === "rejected") {
        setForecastError(forecastResult.reason);
      }
      if (!isLatest()) return;

      setAir(
        airResult.status === "fulfilled"
          ? { data: airResult.value.air_quality || null, error: null }
          : { data: null, error: airResult.reason },
      );
      setWeather({ current, forecast, nextHours, query });
      setLocation(query);
      setLoading(false);
      loadFood(query, id);
      saveSearch(query, id);
    },
    [units, setLocation, loadFood, saveSearch],
  );

  // First visit: show the last place searched. Units change: reload it.
  useEffect(() => {
    if (location) load(location);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [units]);

  async function locateMe() {
    setNotice("");
    const byIp = async (reason) => {
      try {
        const result = await api.detectLocation();
        setNotice(`${reason} Showing your approximate location from your IP address instead (city-level accuracy).`);
        await load(`${result.location.latitude},${result.location.longitude}`);
      } catch (err) {
        setError(err);
      } finally {
        setLocating(false);
      }
    };

    setLocating(true);
    if (!("geolocation" in navigator)) {
      byIp("Your browser does not share its location.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      async (position) => {
        const { latitude, longitude } = position.coords;
        await load(`${latitude.toFixed(4)},${longitude.toFixed(4)}`);
        setLocating(false);
      },
      (geoError) => {
        const reason =
          geoError.code === geoError.PERMISSION_DENIED
            ? "Location access was blocked."
            : "Your device could not find its location.";
        byIp(reason);
      },
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 10 * 60 * 1000 },
    );
  }

  async function selectDay(index) {
    setSelectedDay(index);
    if (index === 0 || !weather?.forecast) return;
    const date = weather.forecast.daily[index].date;
    setDayHours({ hours: null, error: null, loading: true });
    try {
      const result = await api.forecast(weather.query, units, 10, date);
      setDayHours({ hours: result.hourly, error: null, loading: false });
    } catch (err) {
      setDayHours({ hours: null, error: err, loading: false });
    }
  }

  const labels = UNIT_LABELS[units];
  const current = weather?.current;
  const forecast = weather?.forecast;
  const today = forecast?.daily?.[0];
  const nowHour = current?.current?.time?.slice(0, 13);

  // Next 24 hours from "now", or the whole selected day
  let hours = [];
  if (selectedDay === 0 && weather?.nextHours) {
    const start = Math.max(weather.nextHours.findIndex((h) => h.time.slice(0, 13) === nowHour), 0);
    hours = weather.nextHours.slice(start, start + 24);
  } else if (dayHours.hours) {
    hours = dayHours.hours;
  }

  return (
    <div className="page">
      <SearchBar
        value={location}
        onSearch={load}
        onLocate={locateMe}
        busy={loading}
        locating={locating}
      />

      {notice ? <Notice tone="warn" onClose={() => setNotice("")}>{notice}</Notice> : null}
      {weather && !error ? <SavedStatus saved={saved} onRetry={() => saveSearch(weather.query, requestId.current)} /> : null}
      {error ? <ErrorBox error={error} onRetry={() => load(location || weather?.query || "")} /> : null}
      {candidates ? (
        <CandidatePicker
          candidates={candidates}
          onPick={(c) => load(`${c.latitude},${c.longitude}`)}
          onCancel={() => setCandidates(null)}
        />
      ) : null}

      {!weather && !loading && !error && !candidates ? (
        <section className="card welcome">
          <Icon name="today" size={40} />
          <h1>Weather for anywhere</h1>
          <p className="muted">
            Search for a city, landmark, postal code or GPS coordinates, or use your current location.
          </p>
          <div className="chips">
            {EXAMPLES.map((e) => (
              <button key={e.query} type="button" className="chip" onClick={() => load(e.query)}>
                {e.label}
              </button>
            ))}
          </div>
        </section>
      ) : null}

      {loading && !weather ? <Spinner label="Fetching the latest weather…" /> : null}

      {current ? (
        <div className={`weather ${loading ? "is-refreshing" : ""}`}>
          <CurrentCard
            place={current.location}
            current={current.current}
            today={today}
            labels={labels}
            status={current.status}
            original={current.original}
          />

          {forecastError ? <ErrorBox error={forecastError} onRetry={() => load(weather.query)} compact /> : null}

          {forecast ? (
            <>
              <section className="card" aria-labelledby="outlook-title">
                <div className="card__head">
                  <h2 id="outlook-title">
                    {selectedDay === 0 ? "Today's outlook" : `Hourly: ${longDay(forecast.daily[selectedDay].date)}`}
                  </h2>
                  {selectedDay !== 0 ? (
                    <button type="button" className="btn btn--ghost btn--small" onClick={() => selectDay(0)}>
                      Back to now
                    </button>
                  ) : null}
                </div>
                {selectedDay === 0 ? (
                  <p className="outlook">
                    {current.current.conditions} now with {deg(current.current.temperature)}. High of{" "}
                    {deg(today.temp_max)}, low of {deg(today.temp_min)}, and a {today.rain_chance ?? 0}% chance of rain.
                  </p>
                ) : null}
                {dayHours.loading ? <Spinner label="Loading hours…" /> : null}
                {dayHours.error ? <ErrorBox error={dayHours.error} compact onRetry={() => selectDay(selectedDay)} /> : null}
                {!dayHours.loading && !dayHours.error ? <HourlyStrip hours={hours} nowHour={nowHour} /> : null}
              </section>

              <div className="grid-2">
                <DailyForecast
                  days={forecast.daily}
                  units={units}
                  shown={shownDays}
                  onToggle={() => setShownDays(shownDays > 5 ? 5 : forecast.daily.length)}
                  selected={selectedDay}
                  onSelect={selectDay}
                  placeName={current.location.name}
                />
                <div className="stack">
                  <TipsCard
                    tips={buildTips({
                      current: current.current,
                      today,
                      tomorrow: forecast.daily[1],
                      hours: weather.nextHours?.slice(0, 24),
                      air: air.data,
                      units,
                      labels,
                    })}
                  />
                  <AirQualityCard air={air.data} error={air.error} onRetry={() => load(weather.query)} />
                </div>
              </div>

              <DetailsGrid current={current.current} today={today} labels={labels} />

              <FoodCard
                state={food}
                placeName={current.location.name}
                onRetry={() => loadFood(weather.query, requestId.current)}
              />
            </>
          ) : null}

          <p className="muted small credit">
            Weather data by <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">Open-Meteo.com</a>,
            places by <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a>.
          </p>
        </div>
      ) : null}
    </div>
  );
}