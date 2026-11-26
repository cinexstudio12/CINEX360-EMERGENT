import { useCallback, useEffect, useState } from "react";
import { Copy, Link2, Mail, MapPin, Play, Plug, RefreshCw, Trash2, Unplug } from "lucide-react";
import { useDemo } from "../DemoContext";
import { Empty, Panel, Pill } from "../ui";
import { api, apiError } from "@/lib/api";
import { fmtDateTime } from "@/lib/time";

// Automatic POS imports: a file link fetched daily, an address the POS emails reports to, or Square.

export const KINDS = {
  url: { icon: Link2, title: "A link to the export", text: "A Google Sheet published as CSV, or a Dropbox/OneDrive link your POS updates. Fetched every day." },
  email: { icon: Mail, title: "Emailed reports", text: "Many POS systems can email a daily sales report. Send it to your own import address." },
  square: { icon: Plug, title: "Square", text: "Reads payments straight from Square every day. Connect your Square account in a couple of clicks." },
};
const TONE = { ok: "ok", no_new: "muted", needs_mapping: "warn", error: "err", reconnect: "err" };
const LABEL = { ok: "Imported", no_new: "Up to date", needs_mapping: "Needs a one-time setup", error: "Problem", reconnect: "Reconnect needed" };

// What the screen says when Square sends the owner back here (?square=...)
export const SQUARE_RESULTS = {
  connected: "Square is connected. Sales import every night, or press Run now.",
  denied: "Square wasn't connected: access was declined on Square.",
  expired: "That Square sign-in link expired or was already used. Press Connect with Square again.",
  signin: "Sign in as the owner or manager who started the connection, then press Connect with Square again.",
  not_setup: "Connect with Square isn't set up yet.",
  error: "Square couldn't be connected. Please try again.",
};

// The state of a Square source's connection, for its buttons and label
export const squareState = (s) => {
  const c = s?.config || {};
  if (!c.oauth) return "pasted";
  if (c.reconnect_needed || s.last_status === "reconnect") return "reconnect";
  return c.access_token_set ? "connected" : "disconnected";
};

const startSquare = async (notify) => {
  try { window.location.assign((await api.get("/pos/square/connect")).data.url); } catch (ex) { notify(apiError(ex)); }
};

const squareResultFromUrl = () => {
  try {
    const sp = new URLSearchParams(window.location.search);
    const r = sp.get("square");
    if (!r) return null;
    sp.delete("square");
    const rest = sp.toString();
    window.history.replaceState(null, "", window.location.pathname + (rest ? "?" + rest : ""));
    return SQUARE_RESULTS[r] || SQUARE_RESULTS.error;
  } catch { return null; }
};

const PosAutoImports = () => {
  const d = useDemo();
  const [rows, setRows] = useState(null);
  const [adding, setAdding] = useState(null);
  const [running, setRunning] = useState(null);
  const [square, setSquare] = useState(null);
  const load = useCallback(() => api.get("/pos/sources").then((r) => setRows(r.data)).catch(() => setRows([])), []);
  useEffect(() => { load(); }, [load]);
  useEffect(() => { api.get("/pos/square/status").then((r) => setSquare(r.data)).catch(() => setSquare({ configured: false })); }, []);
  const { notify } = d;
  useEffect(() => {
    const msg = squareResultFromUrl();
    if (msg) notify(msg);
  }, [notify]);

  const run = async (s) => {
    setRunning(s.id);
    try { const r = (await api.post(`/pos/sources/${s.id}/run`)).data; d.notify(r.message); } catch (ex) { d.notify(apiError(ex)); }
    setRunning(null); load();
  };
  const toggle = async (s) => {
    await api.put(`/pos/sources/${s.id}`, { kind: s.kind, name: s.name, outlet_id: s.outlet_id, url: s.config.url, create_customers: s.create_customers,
      enabled: !s.enabled, square: s.kind === "square" ? { location_id: s.config.location_id, environment: s.config.environment } : undefined });
    load();
  };
  const remove = async (s) => { await api.delete(`/pos/sources/${s.id}`); load(); };
  const disconnect = async (s) => {
    try { await api.post(`/pos/sources/${s.id}/disconnect`); d.notify("Square disconnected"); } catch (ex) { d.notify(apiError(ex)); }
    load();
  };

  return (
    <div className="space-y-6" data-testid="pos-auto">
      <p className="text-sm text-[var(--text-2)] max-w-2xl">Set this up once and sales arrive every day without uploading. Files use the column layout you saved the first time you imported that file by hand, and bills already imported are skipped.</p>
      {rows === null ? <Empty text="Loading…" /> : rows.length > 0 && (
        <div className="space-y-3" data-testid="pos-sources">
          {rows.map((s) => {
            const K = KINDS[s.kind];
            const sq = s.kind === "square" ? squareState(s) : null;
            return (
              <div key={s.id} className="card p-5 flex flex-col sm:flex-row sm:items-center gap-4" data-testid={`pos-source-${s.kind}`}>
                <K.icon size={18} className="text-[var(--gold)] shrink-0" />
                <div className="flex-1 min-w-0">
                  <p className="font-semibold text-sm flex items-center gap-2 flex-wrap">{s.name}{!s.enabled && <Pill>Off</Pill>}{s.last_status && <Pill tone={TONE[s.last_status]}>{LABEL[s.last_status]}</Pill>}</p>
                  <p className="text-xs muted mt-1 break-all">
                    {s.kind === "url" && s.config.url}
                    {s.kind === "email" && <>Send reports to <b className="text-white" data-testid="pos-source-address">{s.email_address}</b></>}
                    {s.kind === "square" && <span data-testid="pos-square-status">{squareLine(s, sq)}</span>}
                  </p>
                  {sq === "connected" && <SquareLocation source={s} onDone={load} />}
                  {s.last_message && <p className="text-xs mt-1" data-testid="pos-source-message">{s.last_run_at && `${fmtDateTime(s.last_run_at)}: `}{s.last_message}</p>}
                </div>
                <div className="flex gap-2 shrink-0 flex-wrap">
                  {(sq === "reconnect" || sq === "disconnected") && <button className="btn-gold btn-sm" onClick={() => startSquare(d.notify)} disabled={!square?.configured} data-testid="pos-square-reconnect"><RefreshCw size={13} /> {sq === "reconnect" ? "Reconnect" : "Connect"}</button>}
                  {sq === "connected" && <button className="btn-ghost btn-sm" onClick={() => disconnect(s)} data-testid="pos-square-disconnect"><Unplug size={13} /> Disconnect</button>}
                  {s.kind === "email"
                    ? <button className="btn-ghost btn-sm" onClick={() => navigator.clipboard?.writeText(s.email_address).then(() => d.notify("Address copied"), () => {})}><Copy size={13} /> Copy</button>
                    : <button className="btn-ghost btn-sm" onClick={() => run(s)} disabled={running === s.id} data-testid="pos-source-run"><Play size={13} /> {running === s.id ? "Running…" : "Run now"}</button>}
                  <button className="btn-ghost btn-sm" onClick={() => toggle(s)}>{s.enabled ? "Turn off" : "Turn on"}</button>
                  <button className="btn-ghost btn-sm" onClick={() => remove(s)} aria-label="Remove"><Trash2 size={13} /></button>
                </div>
              </div>
            );
          })}
        </div>
      )}
      <div className="grid sm:grid-cols-3 gap-3">
        {Object.entries(KINDS).map(([k, K]) => (
          <button key={k} onClick={() => setAdding(k)} className={`card p-5 text-left hover:border-[var(--line-gold)] ${adding === k ? "border-[var(--line-gold)]" : ""}`} data-testid={`pos-add-${k}`}>
            <p className="font-semibold text-sm flex items-center gap-2"><K.icon size={15} className="text-[var(--gold)]" />{K.title}</p>
            <p className="text-xs muted mt-2">{K.text}</p>
          </button>
        ))}
      </div>
      {adding === "square" && <SquareConnect status={square} notify={d.notify} onDone={() => { setAdding(null); load(); }} />}
      {adding && adding !== "square" && <AddSource kind={adding} onDone={() => { setAdding(null); load(); }} />}
    </div>
  );
};

const squareLine = (s, sq) => {
  const c = s.config;
  const where = c.location_id ? ` · location ${c.location_id}` : "";
  if (sq === "pasted") return `Square ${c.environment} · access token${where}`;
  if (sq === "disconnected") return "Not connected to Square";
  return `${sq === "reconnect" ? "Was connected" : "Connected"} to ${c.merchant_name || "Square"}${c.environment === "sandbox" ? " (sandbox)" : ""}${where || " · all locations"}`;
};

// Square: "Connect with Square" (OAuth), with the pasted-token form behind "Advanced"
export const SquareConnect = ({ status, notify, onDone }) => {
  const [advanced, setAdvanced] = useState(false);
  const [busy, setBusy] = useState(false);
  const ready = !!status?.configured;
  const go = async () => { setBusy(true); await startSquare(notify); setBusy(false); };
  return (
    <>
      <Panel title="Connect Square">
        <div className="space-y-3 text-sm" data-testid="pos-square-connect">
          <p className="text-xs muted max-w-xl">You'll sign in to Square and allow Cinex360 to read your payments and business locations. Cinex360 can't take payments, issue refunds or change anything in Square.</p>
          <button className="btn-gold btn-md" onClick={go} disabled={!ready || busy} data-testid="pos-square-connect-btn"><Plug size={14} /> {busy ? "Opening Square…" : "Connect with Square"}</button>
          {status && !ready && <p className="text-xs text-[var(--warn)]" data-testid="pos-square-not-setup">Connect with Square isn't set up yet. You can paste an access token under Advanced for now.</p>}
          <button type="button" className="text-xs underline muted block" onClick={() => setAdvanced(!advanced)} data-testid="pos-square-advanced">{advanced ? "Hide advanced" : "Advanced: paste an access token instead"}</button>
        </div>
      </Panel>
      {advanced && <AddSource kind="square" onDone={onDone} />}
    </>
  );
};

const SquareLocation = ({ source, onDone }) => {
  const [locs, setLocs] = useState(null);
  const [err, setErr] = useState("");
  const load = async () => { setErr(""); try { setLocs((await api.get(`/pos/sources/${source.id}/square/locations`)).data); } catch (ex) { setErr(apiError(ex)); } };
  const pick = async (e) => {
    const s = source;
    await api.put(`/pos/sources/${s.id}`, { kind: s.kind, name: s.name, outlet_id: s.outlet_id, create_customers: s.create_customers, enabled: s.enabled,
      square: { location_id: e.target.value || null, environment: s.config.environment } });
    setLocs(null); onDone();
  };
  if (locs === null) {
    return (
      <p className="text-xs mt-1">
        {err ? <span className="text-[var(--err)]">{err}</span>
          : <button type="button" className="underline muted inline-flex items-center gap-1" onClick={load} data-testid="pos-square-locations"><MapPin size={11} /> Choose a location</button>}
      </p>
    );
  }
  return (
    <select className="input mt-2 max-w-xs" value={source.config.location_id || ""} onChange={pick} data-testid="pos-square-location-select">
      <option value="">All locations</option>
      {locs.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
    </select>
  );
};

const AddSource = ({ kind, onDone }) => {
  const [f, setF] = useState({ name: { url: "Daily export", email: "Emailed reports", square: "Square" }[kind], url: "", access_token: "", location_id: "", environment: "production", create_customers: true });
  const [err, setErr] = useState("");
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  const save = async (e) => {
    e.preventDefault(); setErr("");
    try {
      await api.post("/pos/sources", { kind, name: f.name, create_customers: f.create_customers, url: kind === "url" ? f.url : undefined,
        square: kind === "square" ? { access_token: f.access_token, location_id: f.location_id || null, environment: f.environment } : undefined });
      onDone();
    } catch (ex) { setErr(apiError(ex)); }
  };
  return (
    <Panel title={`Add: ${KINDS[kind].title}`}>
      <form onSubmit={save} className="grid sm:grid-cols-2 gap-3 text-sm" data-testid="pos-add-form">
        <label className="block"><span className="text-xs muted">Name</span><input className="input mt-1" value={f.name} onChange={set("name")} required /></label>
        {kind === "url" && <label className="block sm:col-span-2"><span className="text-xs muted">Link to the CSV or Excel file</span><input className="input mt-1" type="url" placeholder="https://" value={f.url} onChange={set("url")} required data-testid="pos-add-url" /></label>}
        {kind === "square" && (
          <>
            <label className="block sm:col-span-2"><span className="text-xs muted">Access token (Square Developer Dashboard → your app → Credentials)</span><input className="input mt-1" type="password" autoComplete="off" value={f.access_token} onChange={set("access_token")} required data-testid="pos-add-token" /></label>
            <label className="block"><span className="text-xs muted">Location ID (optional)</span><input className="input mt-1" value={f.location_id} onChange={set("location_id")} /></label>
            <label className="block"><span className="text-xs muted">Account</span><select className="input mt-1" value={f.environment} onChange={set("environment")}><option value="production">Live</option><option value="sandbox">Sandbox (testing)</option></select></label>
          </>
        )}
        {kind === "email" && <p className="sm:col-span-2 text-xs muted">You'll get a private address to put in your POS's report email settings. First, import one of those reports by hand (Import tab) with "remember this layout" ticked.</p>}
        <label className="flex items-center gap-2 sm:col-span-2"><input type="checkbox" checked={f.create_customers} onChange={set("create_customers")} /> Add customers from bills with a phone number or email</label>
        {err && <p className="sm:col-span-2 text-[var(--err)]" role="alert">{err}</p>}
        <button className="btn-gold btn-md sm:col-span-2 justify-self-start" data-testid="pos-add-save">Save</button>
      </form>
    </Panel>
  );
};

export default PosAutoImports;
