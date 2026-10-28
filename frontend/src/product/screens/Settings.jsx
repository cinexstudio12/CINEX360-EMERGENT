import { useEffect, useState } from "react";
import { api } from "../api";
import { useAuth } from "../AuthContext";
import { CsvImporter } from "../components/CsvImporter";
import { BusyButton, ErrorNote, Field } from "../components/ui";
import { formatWhen } from "../format";
import { MarketSummary } from "./Stubs";

const EMPTY_CUSTOM = {
  country: "",
  currency: "",
  timezone: "",
  language: "",
  tone: "",
  date_order: "",
  festival_set_id: "",
  pos_connector: "csv",
  whatsapp_rate_market: "",
};

// Same rule as the API: "*" fits every country. The server rejects a mismatch.
function connectorFits(connector, country) {
  const markets = connector.markets || [];
  if (markets.includes("*")) return true;
  return Boolean(country) && markets.includes(country);
}

export default function Settings() {
  const { token, account, setAccount, logout } = useAuth();
  const [reference, setReference] = useState(null);
  const [custom, setCustom] = useState(EMPTY_CUSTOM);
  const [mode, setMode] = useState("copilot");
  const [maxDiscount, setMaxDiscount] = useState("");
  const [bannedWords, setBannedWords] = useState("");
  const [bannedClaims, setBannedClaims] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [draft, setDraft] = useState("Thanks for coming in. See you soon.");
  const [decision, setDecision] = useState(null);
  const [audit, setAudit] = useState([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api("/reference").then(setReference).catch((err) => setError(err.message));
  }, []);

  const marketKey = JSON.stringify(account?.market || {});
  const rulesKey = JSON.stringify({
    mode: account?.settings?.mode,
    max: account?.settings?.max_discount_pct,
    words: account?.settings?.banned_words,
    claims: account?.settings?.banned_claims,
    hours: account?.settings?.posting_hours,
  });

  useEffect(() => {
    if (!account) return;
    const market = account.market || {};
    setCustom({
      country: market.country || "",
      currency: market.currency || "",
      timezone: market.timezone || "",
      language: market.language || "",
      tone: market.tone || "",
      date_order: market.date_order || "",
      festival_set_id: market.festival_set_id || "",
      pos_connector: market.pos_connector || "csv",
      whatsapp_rate_market: market.whatsapp_rate_market || "",
    });
    // marketKey is the snapshot we sync from. Pausing must not wipe an unsaved custom edit.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [marketKey]);

  useEffect(() => {
    if (!account) return;
    const settings = account.settings || {};
    setMode(settings.mode || "copilot");
    setMaxDiscount(settings.max_discount_pct ?? "");
    setBannedWords((settings.banned_words || []).join(", "));
    setBannedClaims((settings.banned_claims || []).join(", "));
    setStart(settings.posting_hours?.start || "");
    setEnd(settings.posting_hours?.end || "");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rulesKey]);

  async function loadAudit() {
    const body = await api("/outlet/audit", { token });
    setAudit(body.entries || []);
  }

  useEffect(() => {
    loadAudit().catch((err) => setError(err.message));
    // load once when the token is available
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  function phrases(value) {
    return value
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean);
  }

  async function applyPreset(presetId) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      setAccount(await api("/outlet/market", { method: "PUT", token, body: { preset_id: presetId } }));
      setNotice("Market saved.");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function saveCustom(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const body = {
        ...custom,
        country: custom.country.trim().toUpperCase() || null,
        currency: custom.currency.trim().toUpperCase() || null,
        timezone: custom.timezone.trim() || null,
        language: custom.language.trim() || null,
        tone: custom.tone.trim() || null,
        date_order: custom.date_order || null,
        festival_set_id: custom.festival_set_id || null,
        pos_connector: custom.pos_connector || null,
        whatsapp_rate_market: custom.whatsapp_rate_market.trim().toUpperCase() || null,
      };
      setAccount(await api("/outlet/market", { method: "PUT", token, body }));
      setNotice("Market saved.");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function saveGuardrails(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      setAccount(
        await api("/outlet/settings", {
          method: "PUT",
          token,
          body: {
            mode,
            max_discount_pct: maxDiscount === "" ? null : Number(maxDiscount),
            banned_words: phrases(bannedWords),
            banned_claims: phrases(bannedClaims),
            posting_hours_start: start || null,
            posting_hours_end: end || null,
          },
        }),
      );
      setNotice("Safety rules saved.");
      await loadAudit();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function togglePause() {
    setBusy(true);
    setError("");
    try {
      setAccount(await api("/outlet/pause", { method: "POST", token, body: { paused: !account.settings.paused } }));
      await loadAudit();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function runDecision(action) {
    setBusy(true);
    setError("");
    try {
      const body = await api("/outlet/decisions", {
        method: "POST",
        token,
        body: {
          action,
          entity_type: "draft",
          entity_id: "skeleton-draft",
          draft_text: draft,
          note: action === "skip" ? "Skipped from the settings skeleton." : "",
        },
      });
      setDecision(body);
      await loadAudit();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const connectors = (reference?.pos_connectors || []).filter((item) => connectorFits(item, custom.country));
  const timeZone = account?.market?.timezone;

  return (
    <section className="stack" data-testid="settings-screen">
      <ErrorNote>{error}</ErrorNote>
      {notice ? <p className="ok-note">{notice}</p> : null}

      <div className="panel">
        <h2>Pause</h2>
        <p className="quiet">
          Pause blocks every executor. Later sprints must use this gate before a post or a send. This build does not send anything.
        </p>
        <BusyButton
          busy={busy}
          type="button"
          className={account?.settings?.paused ? "btn-gold btn-md" : "btn-ghost btn-md"}
          onClick={togglePause}
          data-testid="pause-toggle"
        >
          {account?.settings?.paused ? "Resume" : "Pause everything"}
        </BusyButton>
      </div>

      <form className="panel" onSubmit={saveGuardrails}>
        <h2>Mode and guardrails</h2>
        <p className="quiet">Advisor recommends only. Co-pilot can prepare a send, and still waits for your approval. There is no auto-pilot.</p>
        <div className="chips" style={{ margin: "0.8rem 0" }}>
          {[
            ["advisor", "Advisor"],
            ["copilot", "Co-pilot"],
          ].map(([value, label]) => (
            <button key={value} type="button" className={mode === value ? "chip on" : "chip"} onClick={() => setMode(value)} data-testid={`mode-${value}`}>
              {label}
            </button>
          ))}
        </div>
        <Field label="Max discount %" hint="Leave empty and any percentage in a draft is blocked.">
          <input value={maxDiscount} onChange={(e) => setMaxDiscount(e.target.value)} inputMode="decimal" data-testid="max-discount" />
        </Field>
        <Field label="Blocked words" hint="Comma separated. Checked on drafts before they can be approved.">
          <input value={bannedWords} onChange={(e) => setBannedWords(e.target.value)} />
        </Field>
        <Field label="Blocked claims" hint="Comma separated. Refunds and guaranteed bookings are always blocked as well.">
          <input value={bannedClaims} onChange={(e) => setBannedClaims(e.target.value)} />
        </Field>
        {reference ? (
          <p className="hint">Always blocked: {reference.guardrail_policy.always_block_phrases.join(", ")}.</p>
        ) : null}
        <Field label="Posting hours start" hint="Outlet local time. Leave both empty for no window.">
          <input type="time" value={start} onChange={(e) => setStart(e.target.value)} />
        </Field>
        <Field label="Posting hours end">
          <input type="time" value={end} onChange={(e) => setEnd(e.target.value)} />
        </Field>
        <BusyButton busy={busy} type="submit" data-testid="save-guardrails">
          Save rules
        </BusyButton>
      </form>

      <div className="panel">
        <h2>Market</h2>
        <MarketSummary resolved={account?.resolved_market} />
        <div className="stack" style={{ marginTop: "0.8rem" }}>
          {(reference?.presets || []).map((preset) => (
            <button
              key={preset.id}
              type="button"
              className={account?.market?.preset_id === preset.id ? "preset active" : "preset"}
              onClick={() => applyPreset(preset.id)}
              disabled={busy}
              data-testid={`settings-preset-${preset.id}`}
            >
              <strong>{preset.label}</strong>
              <span>
                {preset.summary.currency} · {preset.summary.timezone}
              </span>
              <span>{preset.summary.festival_set?.label}</span>
              <span>{preset.summary.pos_options.map((item) => item.label).join(", ")}</span>
            </button>
          ))}
        </div>
        <details>
          <summary>Edit the fields yourself</summary>
          <form onSubmit={saveCustom}>
            <Field label="Country code">
              <input value={custom.country} onChange={(e) => setCustom({ ...custom, country: e.target.value })} />
            </Field>
            <Field label="Currency code">
              <input value={custom.currency} onChange={(e) => setCustom({ ...custom, currency: e.target.value })} />
            </Field>
            <Field label="IANA time zone" hint="For example the value shown on a preset.">
              <input value={custom.timezone} onChange={(e) => setCustom({ ...custom, timezone: e.target.value })} />
            </Field>
            <Field label="Language">
              <input value={custom.language} onChange={(e) => setCustom({ ...custom, language: e.target.value })} />
            </Field>
            <Field label="Tone">
              <textarea value={custom.tone} onChange={(e) => setCustom({ ...custom, tone: e.target.value })} />
            </Field>
            <Field label="Date order for CSV slash dates">
              <select value={custom.date_order} onChange={(e) => setCustom({ ...custom, date_order: e.target.value })}>
                <option value="">Not set</option>
                <option value="DMY">DMY — day/month/year</option>
                <option value="MDY">MDY — month/day/year</option>
                <option value="YMD">YMD — year/month/day</option>
              </select>
            </Field>
            <Field label="Festival set">
              <select value={custom.festival_set_id} onChange={(e) => setCustom({ ...custom, festival_set_id: e.target.value })}>
                <option value="">None</option>
                {(reference?.festival_sets || []).map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.label}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="POS connector">
              <select value={custom.pos_connector} onChange={(e) => setCustom({ ...custom, pos_connector: e.target.value })}>
                {connectors.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.label}
                    {item.status === "stub" ? " (not connected)" : ""}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="WhatsApp rate market" hint="Must match a market id on a rate card. An unknown id saves, and the rate shows as not configured.">
              <input value={custom.whatsapp_rate_market} onChange={(e) => setCustom({ ...custom, whatsapp_rate_market: e.target.value })} />
            </Field>
            <BusyButton busy={busy} type="submit">
              Save custom market
            </BusyButton>
          </form>
        </details>
      </div>

      <div className="panel">
        <h2>POS bills</h2>
        <CsvImporter token={token} />
      </div>

      <div className="panel" data-testid="executor-skeleton">
        <h2>Executor gate</h2>
        <p className="quiet">
          Try Approve, then Execute. Advisor mode and Pause both block Execute. A draft that promises a refund cannot be approved. This does not post or send.
        </p>
        <Field label="Sample draft">
          <textarea value={draft} onChange={(e) => setDraft(e.target.value)} data-testid="sample-draft" />
        </Field>
        <div className="row-actions">
          <button className="btn-ghost btn-md" type="button" onClick={() => runDecision("approve")} data-testid="decision-approve">
            Approve
          </button>
          <button className="btn-ghost btn-md" type="button" onClick={() => runDecision("skip")} data-testid="decision-skip">
            Skip
          </button>
          <button className="btn-gold btn-md" type="button" onClick={() => runDecision("execute")} data-testid="decision-execute">
            Execute
          </button>
        </div>
        {decision ? (
          <p className={decision.outcome === "blocked" ? "error-note" : "ok-note"} data-testid="decision-result">
            {decision.outcome}
            {decision.reasons?.length ? `: ${decision.reasons.join(" ")}` : ""}. {decision.note}
          </p>
        ) : null}
      </div>

      <div className="panel">
        <h2>Audit log</h2>
        <p className="quiet">Who did what, and when. Blocked attempts are kept too.</p>
        {audit.length === 0 ? <p className="hint">No entries yet.</p> : null}
        {audit.map((entry) => (
          <article className="audit-item" key={entry.id}>
            <strong>
              {entry.action} · {entry.outcome}
            </strong>
            <p>
              {entry.actor_name} · {formatWhen(entry.created_at, timeZone)}
              {entry.entity_id ? ` · ${entry.entity_type} ${entry.entity_id}` : ""}
            </p>
            {entry.reasons?.length ? <p>{entry.reasons.join(" ")}</p> : null}
          </article>
        ))}
      </div>

      <button className="btn-ghost btn-md" type="button" onClick={logout} data-testid="logout">
        Log out
      </button>
    </section>
  );
}
