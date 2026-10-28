import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../AuthContext";
import { CsvImporter } from "../components/CsvImporter";
import { BusyButton, ErrorNote, Field } from "../components/ui";
import { rateLabel } from "../format";

const COPY = {
  market: {
    title: "Where is this outlet?",
    hint: "Choosing a preset fills currency, time zone, language, festival list and POS options from configuration. Nothing is hard-coded.",
  },
  menu: {
    title: "What’s on the menu?",
    hint: "Upload a photo, PDF, CSV or text file, or type dishes. You confirm the list before it is saved. Photos are not read in this build.",
  },
  average_bill: {
    title: "What’s a typical bill?",
    hint: "A rough average is enough. The currency is the one on this outlet.",
  },
  seating: { title: "How many seats?", hint: "Indoor and outdoor together." },
  service_mix: { title: "Dine-in or delivery?", hint: "A rough split is fine. The two sides always add up to 100." },
  peak_days: { title: "Which days are busy?", hint: "Used later to suggest when to post." },
  goal: { title: "What should get better first?", hint: "Pick a suggestion or write your own." },
  monthly_budget: { title: "Monthly marketing budget?", hint: "This caps how large offers should be. It is not a charge." },
  pos_csv: {
    title: "Upload a POS export",
    hint: "Optional. CSV is the fallback until a live POS connector exists. You can skip and do this later.",
  },
};

const DAY_LABEL = { mon: "Mon", tue: "Tue", wed: "Wed", thu: "Thu", fri: "Fri", sat: "Sat", sun: "Sun" };

export default function Onboarding() {
  const { token, account, setAccount } = useAuth();
  const [reference, setReference] = useState(null);
  const [profile, setProfile] = useState(null);
  const [step, setStep] = useState("market");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [averageBill, setAverageBill] = useState("");
  const [seating, setSeating] = useState("");
  const [dineIn, setDineIn] = useState(70);
  const [days, setDays] = useState(["fri", "sat", "sun"]);
  const [goal, setGoal] = useState("");
  const [budget, setBudget] = useState("");
  const [menuItems, setMenuItems] = useState([]);
  const [menuNote, setMenuNote] = useState("");
  const [menuSource, setMenuSource] = useState("typed");
  const [menuReady, setMenuReady] = useState(false);

  useEffect(() => {
    let cancelled = false;
    Promise.all([api("/reference"), api("/outlet/onboarding", { token })])
      .then(([ref, onboard]) => {
        if (cancelled) return;
        setReference(ref);
        setProfile(onboard);
        setStep(onboard.next_step || "market");
      })
      .catch((err) => {
        if (!cancelled) setError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  useEffect(() => {
    if (!profile || menuReady) return;
    const draft = profile.menu_draft?.items || [];
    const saved = (profile.menu_items || []).map((item) => ({ name: item.name, price: item.price || "" }));
    setMenuItems(draft.length ? draft : saved);
    setMenuNote(profile.menu_draft?.note || "");
    setMenuReady(true);
  }, [profile, menuReady]);

  const steps = reference?.onboarding?.steps || [];
  const index = steps.indexOf(step);
  const currency = account?.market?.currency;

  async function saveMarket(body) {
    setBusy(true);
    setError("");
    try {
      const bundle = await api("/outlet/market", { method: "PUT", token, body });
      setAccount(bundle);
      advance();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function saveAnswer(field, value, skipped = false) {
    setBusy(true);
    setError("");
    try {
      const body = await api("/outlet/onboarding/answers", {
        method: "PUT",
        token,
        body: { field, value, skipped },
      });
      setProfile((current) => ({ ...(current || {}), answers: body.answers, next_step: body.next_step }));
      advance();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function advance() {
    if (index < 0 || index >= steps.length - 1) {
      setStep("done");
      return;
    }
    setStep(steps[index + 1]);
  }

  function back() {
    if (index > 0) setStep(steps[index - 1]);
  }

  async function parseFile(file) {
    setBusy(true);
    setError("");
    try {
      const data = new FormData();
      data.append("file", file);
      const body = await api("/outlet/menu/parse", { method: "POST", token, formData: data });
      setMenuItems(body.items || []);
      setMenuNote(body.note || "");
      setMenuSource("upload");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function confirmMenu() {
    const items = menuItems
      .map((item) => ({ name: item.name.trim(), price: (item.price || "").trim() || null }))
      .filter((item) => item.name);
    if (!items.length) {
      setError("Add at least one dish, or skip this step.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await api("/outlet/menu/confirm", { method: "POST", token, body: { items, source: menuSource } });
      advance();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (!reference || !profile) {
    return <p className="quiet">{error || "Loading setup…"}</p>;
  }

  if (step === "done") {
    return (
      <section className="stack" data-testid="onboarding-done">
        <h2>Setup is saved</h2>
        <p className="quiet">
          Skipped questions stay on Today as missing evidence. They lower confidence later. They are not filled in for you.
        </p>
        <div className="row-actions">
          <button className="btn-ghost btn-md" type="button" onClick={() => setStep("menu")}>
            Edit menu
          </button>
          <button className="btn-ghost btn-md" type="button" onClick={() => setStep("pos_csv")}>
            Upload bills
          </button>
          <Link className="btn-gold btn-md" to="/app/today">
            Go to Today
          </Link>
        </div>
      </section>
    );
  }

  const copy = COPY[step] || { title: step, hint: "" };

  return (
    <section className="stack" data-testid="onboarding">
      <p className="hint">
        Step {index + 1} of {steps.length}. You can skip any question. Progress is saved as you go.
      </p>
      <div className="panel">
        <h2>{copy.title}</h2>
        <p className="quiet">{copy.hint}</p>
        <div style={{ marginTop: "0.9rem" }}>
          {step === "market" ? (
            <div className="stack">
              {reference.presets.map((preset) => (
                <button
                  key={preset.id}
                  type="button"
                  className={account?.market?.preset_id === preset.id ? "preset active" : "preset"}
                  onClick={() => saveMarket({ preset_id: preset.id })}
                  disabled={busy}
                  data-testid={`preset-${preset.id}`}
                >
                  <strong>{preset.label}</strong>
                  <span>
                    {preset.summary.currency} · {preset.summary.timezone}
                  </span>
                  <span>{preset.summary.language} · {preset.summary.festival_set?.label}</span>
                  <span>POS: {preset.summary.pos_options.map((item) => item.label).join(", ")}</span>
                  <span>{rateLabel(preset.summary.marketing_rate)}</span>
                </button>
              ))}
            </div>
          ) : null}

          {step === "menu" ? (
            <div className="stack">
              {menuNote ? <p className="hint">{menuNote}</p> : null}
              <label className="field">
                <span>Upload a menu</span>
                <input
                  type="file"
                  accept=".txt,.csv,.pdf,image/*"
                  onChange={(event) => {
                    const file = event.target.files?.[0];
                    event.target.value = "";
                    if (file) parseFile(file);
                  }}
                  data-testid="menu-file"
                />
              </label>
              {menuItems.map((item, itemIndex) => (
                <div className="menu-row" key={itemIndex}>
                  <input
                    value={item.name}
                    placeholder="Dish"
                    aria-label="Dish name"
                    onChange={(event) =>
                      setMenuItems((current) =>
                        current.map((row, i) => (i === itemIndex ? { ...row, name: event.target.value } : row)),
                      )
                    }
                  />
                  <input
                    value={item.price || ""}
                    placeholder="Price"
                    inputMode="decimal"
                    aria-label="Price"
                    onChange={(event) =>
                      setMenuItems((current) =>
                        current.map((row, i) => (i === itemIndex ? { ...row, price: event.target.value } : row)),
                      )
                    }
                  />
                  <button
                    type="button"
                    className="btn-ghost btn-sm"
                    aria-label="Remove dish"
                    onClick={() => setMenuItems((current) => current.filter((_, i) => i !== itemIndex))}
                  >
                    ×
                  </button>
                </div>
              ))}
              <button
                type="button"
                className="btn-ghost btn-sm"
                onClick={() => setMenuItems((current) => [...current, { name: "", price: "" }])}
              >
                Add a dish
              </button>
              <p className="hint">
                {currency
                  ? `Confirmed prices are stored in ${currency}.`
                  : "Currency is not set, so prices are stored as numbers until you pick a market."}
              </p>
              <BusyButton busy={busy} type="button" onClick={confirmMenu} data-testid="menu-confirm">
                Confirm menu
              </BusyButton>
            </div>
          ) : null}

          {step === "average_bill" ? (
            <Field label={currency ? `Average bill (${currency})` : "Average bill"} hint={currency ? "" : "Currency is not set yet."}>
              <input value={averageBill} onChange={(e) => setAverageBill(e.target.value)} inputMode="decimal" data-testid="average-bill" />
            </Field>
          ) : null}

          {step === "seating" ? (
            <Field label="Seats">
              <input value={seating} onChange={(e) => setSeating(e.target.value)} inputMode="numeric" data-testid="seating" />
            </Field>
          ) : null}

          {step === "service_mix" ? (
            <Field label={`Dine-in ${dineIn}% · Delivery ${100 - dineIn}%`}>
              <input type="range" min="0" max="100" value={dineIn} onChange={(e) => setDineIn(Number(e.target.value))} data-testid="service-mix" />
            </Field>
          ) : null}

          {step === "peak_days" ? (
            <div className="chips">
              {(reference.onboarding.peak_day_options || []).map((day) => (
                <button
                  key={day}
                  type="button"
                  className={days.includes(day) ? "chip on" : "chip"}
                  onClick={() =>
                    setDays((current) => (current.includes(day) ? current.filter((item) => item !== day) : [...current, day]))
                  }
                >
                  {DAY_LABEL[day] || day}
                </button>
              ))}
            </div>
          ) : null}

          {step === "goal" ? (
            <>
              <div className="chips" style={{ marginBottom: "0.8rem" }}>
                {reference.onboarding.goals.map((item) => (
                  <button key={item} type="button" className={goal === item ? "chip on" : "chip"} onClick={() => setGoal(item)}>
                    {item}
                  </button>
                ))}
              </div>
              <Field label="Or write your own">
                <input value={goal} onChange={(e) => setGoal(e.target.value)} data-testid="goal" />
              </Field>
            </>
          ) : null}

          {step === "monthly_budget" ? (
            <Field label={currency ? `Budget (${currency})` : "Budget"}>
              <input value={budget} onChange={(e) => setBudget(e.target.value)} inputMode="decimal" data-testid="budget" />
            </Field>
          ) : null}

          {step === "pos_csv" ? <CsvImporter token={token} onImported={() => setStep("done")} /> : null}
        </div>
        <ErrorNote>{error}</ErrorNote>
        <div className="row-actions">
          {index > 0 ? (
            <button className="btn-ghost btn-md" type="button" onClick={back}>
              Back
            </button>
          ) : null}
          {step === "average_bill" ? (
            <BusyButton busy={busy} type="button" onClick={() => saveAnswer("average_bill", averageBill)} data-testid="save-step">
              Save
            </BusyButton>
          ) : null}
          {step === "seating" ? (
            <BusyButton busy={busy} type="button" onClick={() => saveAnswer("seating", seating)} data-testid="save-step">
              Save
            </BusyButton>
          ) : null}
          {step === "service_mix" ? (
            <BusyButton
              busy={busy}
              type="button"
              onClick={() => saveAnswer("service_mix", { dine_in_pct: dineIn, delivery_pct: 100 - dineIn })}
              data-testid="save-step"
            >
              Save
            </BusyButton>
          ) : null}
          {step === "peak_days" ? (
            <BusyButton busy={busy} type="button" onClick={() => saveAnswer("peak_days", days)} data-testid="save-step">
              Save
            </BusyButton>
          ) : null}
          {step === "goal" ? (
            <BusyButton busy={busy} type="button" onClick={() => saveAnswer("goal", goal)} data-testid="save-step">
              Save
            </BusyButton>
          ) : null}
          {step === "monthly_budget" ? (
            <BusyButton busy={busy} type="button" onClick={() => saveAnswer("monthly_budget", budget)} data-testid="save-step">
              Save
            </BusyButton>
          ) : null}
          <button
            className="btn-ghost btn-md"
            type="button"
            onClick={() => (step === "market" ? saveMarket({ skipped: true }) : saveAnswer(step, null, true))}
            data-testid="skip-step"
          >
            Skip
          </button>
        </div>
      </div>
    </section>
  );
}
