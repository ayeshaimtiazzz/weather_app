// Extras: weather-matched food (Today page) and the map (record page).
import { useEffect, useState } from "react";
import { api } from "../api.js";
import Icon from "./Icons.jsx";
import { ErrorBox, Notice, Spinner } from "./Feedback.jsx";
import RecipeView from "./RecipeView.jsx";

// Load once when the tab is first opened; reload when `version` changes
function useExtra(loader, id, version) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let alive = true;
    setState({ data: null, error: null, loading: true });
    loader(id)
      .then((data) => alive && setState({ data, error: null, loading: false }))
      .catch((error) => alive && setState({ data: null, error, loading: false }));
    return () => {
      alive = false;
    };
  }, [loader, id, version, attempt]);
  return { ...state, retry: () => setAttempt((a) => a + 1) };
}

// ---------- food ----------

const BAND_ICON = { cold: "flame", hot: "snow", mild: "leaf" };

function DishCard({ dish, band }) {
  const [image, setImage] = useState(dish.thumbnail ? `${dish.thumbnail}/medium` : null);
  const [open, setOpen] = useState(false);
  return (
    <article className="dish">
      <button type="button" className="dish__photo" onClick={() => setOpen(true)} aria-label={`Open the ${dish.name} recipe`}>
        {image ? (
          <img
            src={image}
            alt=""
            loading="lazy"
            // fall back to the full-size picture if the preview size is missing
            onError={() => setImage(image === dish.thumbnail ? null : dish.thumbnail)}
          />
        ) : (
          <span className="dish__nophoto"><Icon name="chef" size={36} /></span>
        )}
        {dish.cuisine ? <span className="dish__cuisine">{dish.cuisine}</span> : null}
      </button>
      <div className="dish__body">
        <h3>{dish.name}</h3>
        <p className={`dish__why dish__why--${band}`}>
          <Icon name={BAND_ICON[band] || "leaf"} size={16} /> {dish.why}
        </p>
        {dish.category ? <span className="tag">{dish.category}</span> : null}
        <div className="dish__actions">
          <button type="button" className="btn btn--small btn--primary" onClick={() => setOpen(true)}>
            <Icon name="chef" size={16} /> View recipe
          </button>
          <a className="btn btn--small btn--ghost" href={dish.video_url} target="_blank" rel="noreferrer">
            <Icon name="play" size={16} /> Video
          </a>
        </div>
      </div>
      {open ? (
        <RecipeView dish={dish} band={band} image={dish.thumbnail || image} onClose={() => setOpen(false)} />
      ) : null}
    </article>
  );
}

// "What to eat" card on the weather page, ranked for the coming days' forecast
export function FoodCard({ state, placeName, onRetry }) {
  return (
    <section className="card" aria-labelledby="food-title">
      <div className="card__head">
        <h2 id="food-title">What to eat in {placeName} this week</h2>
      </div>
      {state.loading ? <Spinner label="Finding local dishes for this weather…" /> : null}
      {state.error ? <ErrorBox error={state.error} onRetry={onRetry} compact /> : null}
      {state.data ? <FoodView data={state.data} /> : null}
    </section>
  );
}

function FoodView({ data }) {
  const { weather } = data;
  return (
    <div className="food">
      <div className={`food__weather food__weather--${weather.band}`}>
        <Icon name={BAND_ICON[weather.band]} size={22} />
        <div>
          <strong>Picked for the next {data.days} day{data.days === 1 ? "" : "s"} of weather</strong>
          <p>{weather.summary}</p>
        </div>
      </div>
      {data.note ? <Notice>{data.note}</Notice> : null}
      {data.dishes.length === 0 ? (
        <p className="muted">No dishes found.</p>
      ) : (
        <div className="dishes">
          {data.dishes.map((dish) => <DishCard key={dish.id} dish={dish} band={weather.band} />)}
        </div>
      )}
      <p className="muted small">Recipes and photos from TheMealDB.</p>
    </div>
  );
}

// ---------- map ----------

export function MapSection({ recordId, version }) {
  const { data, error, loading, retry } = useExtra(api.recordMap, recordId, version);
  if (loading) return <Spinner label="Loading map…" />;
  if (error) return <ErrorBox error={error} onRetry={retry} />;
  return (
    <div className="map">
      <iframe
        title={`Map of ${data.label}`}
        src={data.google_embed_url || data.embed_url}
        loading="lazy"
        referrerPolicy="no-referrer-when-downgrade"
      />
      <div className="map__links">
        <a className="btn btn--primary btn--small" href={data.google_maps_url} target="_blank" rel="noreferrer">
          <Icon name="map" size={16} /> Open in Google Maps
        </a>
        <a className="btn btn--ghost btn--small" href={data.directions_url} target="_blank" rel="noreferrer">
          <Icon name="pin" size={16} /> Directions
        </a>
        <a className="btn btn--ghost btn--small" href={data.openstreetmap_url} target="_blank" rel="noreferrer">
          OpenStreetMap <Icon name="external" size={14} />
        </a>
      </div>
      <p className="muted small">{data.label} · {data.latitude}, {data.longitude}</p>
    </div>
  );
}