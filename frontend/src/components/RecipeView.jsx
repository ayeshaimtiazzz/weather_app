// Full recipe view: photo and summary on top, then ingredients beside
// numbered steps, like a cookbook page. Opens over the weather page.
import { useEffect, useRef, useState } from "react";
import Icon from "./Icons.jsx";

const STEP_LABEL_ONLY = /^(step\s*)?\d+\s*[.:)]?$/i;          // "STEP 1", "1."
const STEP_PREFIX = /^(step\s*\d+\s*[:.)\-–]?\s*|\d+\s*[.)]\s+)/i; // "Step 2: ", "3) "

// TheMealDB sends one block of text. Turn it into steps: one per line when
// it has lines, otherwise two sentences per step.
export function splitSteps(text) {
  const lines = (text || "")
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line && !STEP_LABEL_ONLY.test(line))
    .map((line) => line.replace(STEP_PREFIX, "").trim())
    .filter(Boolean);
  if (lines.length > 1) return lines;

  const sentences = (lines[0] || "").match(/[^.!?]+[.!?]+["')]?\s*|[^.!?]+$/g) || [];
  const steps = [];
  for (let i = 0; i < sentences.length; i += 2) {
    steps.push(sentences.slice(i, i + 2).join("").trim());
  }
  return steps.filter(Boolean);
}

const BAND_ICON = { cold: "flame", hot: "snow", mild: "leaf" };

export default function RecipeView({ dish, band, image, onClose }) {
  const dialog = useRef(null);
  const [done, setDone] = useState([]);
  const steps = splitSteps(dish.instructions);

  useEffect(() => {
    const element = dialog.current;
    if (!element.open) element.showModal();       // focus stays inside, Esc works
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";      // the page behind stays still
    return () => {
      document.body.style.overflow = previous;
      if (element.open) element.close();
    };
  }, []);

  const toggle = (i) => setDone((d) => (d.includes(i) ? d.filter((x) => x !== i) : [...d, i]));

  return (
    <dialog
      ref={dialog}
      className="recipe"
      aria-labelledby="recipe-title"
      onCancel={(event) => {
        event.preventDefault(); // Esc: close through React state
        onClose();
      }}
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose(); // click outside
      }}
    >
      <div className="recipe__sheet">
        <button type="button" className="recipe__close" onClick={onClose} aria-label="Close recipe">
          <Icon name="close" size={22} />
        </button>

        <header className="recipe__hero">
          <div className="recipe__photo">
            {image ? <img src={image} alt={dish.name} /> : <Icon name="chef" size={48} />}
          </div>
          <div className="recipe__intro">
            <p className="recipe__eyebrow">
              {[dish.cuisine, dish.category].filter(Boolean).join(" · ")}
            </p>
            <h2 id="recipe-title">{dish.name}</h2>
            <p className={`recipe__why dish__why--${band}`}>
              <Icon name={BAND_ICON[band] || "leaf"} size={18} /> {dish.why}
            </p>
            <dl className="recipe__meta">
              <div><dt>Ingredients</dt><dd>{dish.ingredients.length}</dd></div>
              <div><dt>Steps</dt><dd>{steps.length}</dd></div>
              {dish.cuisine ? <div><dt>Cuisine</dt><dd>{dish.cuisine}</dd></div> : null}
            </dl>
            <div className="recipe__actions">
              <a className="btn btn--primary" href={dish.video_url} target="_blank" rel="noreferrer">
                <Icon name="play" size={18} />
                {dish.video_source === "themealdb" ? "Watch how to cook" : "Find cooking videos"}
              </a>
              {dish.source_url ? (
                <a className="btn btn--ghost" href={dish.source_url} target="_blank" rel="noreferrer">
                  Original recipe <Icon name="external" size={16} />
                </a>
              ) : null}
            </div>
          </div>
        </header>

        <div className="recipe__body">
          <section className="recipe__ingredients" aria-labelledby="ingredients-title">
            <h3 id="ingredients-title">Ingredients</h3>
            <p className="recipe__hint">Tick them off as you go.</p>
            <ul>
              {dish.ingredients.map((item, i) => (
                <li key={i}>
                  <label className={done.includes(i) ? "is-done" : ""}>
                    <input type="checkbox" checked={done.includes(i)} onChange={() => toggle(i)} />
                    <span>{item}</span>
                  </label>
                </li>
              ))}
            </ul>
          </section>

          <section className="recipe__steps" aria-labelledby="steps-title">
            <h3 id="steps-title">Preparation</h3>
            {steps.length === 0 ? <p className="muted">No instructions provided.</p> : null}
            <ol>
              {steps.map((step, i) => (
                <li key={i}>
                  <h4>Step {i + 1}</h4>
                  <p>{step}</p>
                </li>
              ))}
            </ol>
            <p className="recipe__credit">Recipe from TheMealDB.</p>
          </section>
        </div>
      </div>
    </dialog>
  );
}
