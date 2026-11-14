import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Camera, Check, FileSpreadsheet, Plug, Trash2, Undo2, Upload } from "lucide-react";
import { useDemo } from "../DemoContext";
import { Panel, Pill, Seg, Empty, Table } from "../ui";
import { fmt } from "@/services";
import { api, apiError } from "@/lib/api";
import { fmtDate, fmtDateTime, todayInBusiness } from "@/lib/time";
import PosAutoImports from "./PosAutoImports";

// POS data: bring sales in from the restaurant's own POS by CSV export, a photo of a report,
// or (later) a direct integration. Imported bills become visits on the CRM.

// How sure the importer is about each column match: [pill tone, label]
const CONFIDENCE = { high: ["ok", "Sure"], medium: ["warn", "Likely"], low: ["warn", "Check"], ai: ["gold", "AI"], saved: ["ok", "Saved"] };
const DATE_ORDERS = [["dmy", "Day first (21/06/2024)"], ["mdy", "Month first (06/21/2024)"], ["ymd", "Year first (2024-06-21)"]];
const when = (iso) => fmtDateTime(iso);
const money = (n) => (n === null || n === undefined || n === "" ? "—" : fmt.money(n, Number(n) % 1 ? 2 : 0));
const today = todayInBusiness;
const dayLabel = (iso) => fmtDate(iso);

export default function PosModule() {
  const d = useDemo();
  const tab = d.tab || "import";
  return (
    <div className="space-y-6" data-testid="pos-module">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">POS</h1><p className="text-sm muted mt-1">Bring in sales from the POS you already use.</p></div>
        {d.workspace && <Seg options={[["import", "Import"], ["auto", "Automatic"], ["history", "History"], ["integrations", "Integrations"]]} value={tab} onChange={d.setTab} testId="pos-tab" />}
      </div>
      {!d.workspace ? <SignedOut /> : tab === "history" ? <History /> : tab === "integrations" ? <Integrations /> : tab === "auto" ? <PosAutoImports /> : <Import onDone={() => d.setTab("history")} />}
    </div>
  );
}

const SignedOut = () => {
  const d = useDemo();
  return (
  <Panel title="Import your POS sales" sub={d.user ? "Available in your workspace" : "Available with a free account"}>
    <ul className="text-sm text-[var(--text-2)] space-y-2 list-disc pl-5">
      <li>Upload the CSV sales export from your POS</li>
      <li>Snap a photo of a bill list or end-of-day report</li>
      <li>Request a direct connection to Qashier, VIVIPOS, StoreHub and others</li>
    </ul>
    {d.user
      ? <Link to="/?m=pos" className="btn-gold btn-md mt-6" data-testid="pos-workspace-btn">Import in my workspace</Link>
      : <Link to="/signup" className="btn-gold btn-md mt-6" data-testid="pos-signup-btn">Sign up to import</Link>}
  </Panel>
  );
};

// --- Import tab ---------------------------------------------------------------

const Import = ({ onDone }) => {
  const [mode, setMode] = useState(null); // null | "csv" | "photo"
  const [outlets, setOutlets] = useState([]);
  useEffect(() => { api.get("/outlets").then((r) => setOutlets(r.data)).catch(() => {}); }, []);

  if (mode === "csv") return <FileImport outlets={outlets} onCancel={() => setMode(null)} onDone={onDone} />;
  if (mode === "photo") return <PhotoImport outlets={outlets} onCancel={() => setMode(null)} onDone={onDone} />;
  return (
    <div className="space-y-4">
      <div className="grid sm:grid-cols-2 gap-4">
        <button className="card p-6 text-left hover:border-[var(--line-gold)] transition-colors" onClick={() => setMode("csv")} data-testid="pos-csv-card">
          <FileSpreadsheet className="text-[var(--gold)]" size={22} />
          <p className="font-semibold mt-4">Upload a sales export</p>
          <p className="text-sm muted mt-1">The CSV or Excel export from any POS, any layout and date range. We work out the columns; you check them before anything is saved.</p>
        </button>
        <button className="card p-6 text-left hover:border-[var(--line-gold)] transition-colors" onClick={() => setMode("photo")} data-testid="pos-photo-card">
          <Camera className="text-[var(--gold)]" size={22} />
          <p className="font-semibold mt-4">Snap a photo</p>
          <p className="text-sm muted mt-1">Photograph a bill list, a receipt or the end-of-day (Z) report. We read it, you check it, then save.</p>
        </button>
      </div>
      <DayTotalsForm outlets={outlets} />
    </div>
  );
};

const OutletSelect = ({ outlets, value, onChange }) => outlets.length > 1 && (
  <label className="text-xs muted">Outlet
    <select className="input mt-1 appearance-none" value={value} onChange={(e) => onChange(e.target.value)} data-testid="pos-outlet">
      {outlets.map((o) => <option key={o.id} value={o.id} className="bg-[#111]">{o.name}</option>)}
    </select>
  </label>
);

const FileImport = ({ outlets, onCancel, onDone }) => {
  const [file, setFile] = useState(null); // response from POST /pos/files
  const [mapping, setMapping] = useState({});
  const [opts, setOpts] = useState({ date_order: "dmy", row_shape: "bills", default_date: "", outlet_id: "", create_customers: true });
  const [preview, setPreview] = useState(null);
  const [checking, setChecking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [result, setResult] = useState(null);

  const upload = async (f) => {
    if (!f) return;
    setBusy(true); setErr(""); setPreview(null);
    const form = new FormData();
    form.append("file", f);
    try {
      const r = await api.post("/pos/files", form);
      setFile(r.data);
      setMapping(r.data.proposal.mapping);
      setOpts((o) => ({ ...o, ...r.data.proposal.options }));
    } catch (ex) { setErr(apiError(ex)); }
    finally { setBusy(false); }
  };

  const body = () => ({
    mapping: Object.fromEntries(Object.entries(mapping).filter(([, v]) => v)),
    date_order: opts.date_order, row_shape: opts.row_shape, create_customers: opts.create_customers,
    default_date: opts.default_date || null, outlet_id: opts.outlet_id || null,
  });

  // Re-check the whole file whenever the mapping or options change; nothing is saved
  useEffect(() => {
    if (!file) return undefined;
    let live = true;
    const t = setTimeout(async () => {
      setChecking(true);
      try {
        const r = await api.post(`/pos/files/${file.file_id}/preview`, body());
        if (live) { setPreview(r.data); setErr(""); }
      } catch (ex) { if (live) { setPreview(null); setErr(apiError(ex)); } }
      finally { if (live) setChecking(false); }
    }, 350);
    return () => { live = false; clearTimeout(t); };
  }, [file, mapping, opts]); // eslint-disable-line react-hooks/exhaustive-deps

  const doImport = async () => {
    setBusy(true); setErr("");
    try {
      const r = await api.post(`/pos/files/${file.file_id}/import`, body());
      setResult(r.data);
    } catch (ex) { setErr(apiError(ex)); }
    finally { setBusy(false); }
  };

  if (result) return <ImportResult result={result} onAgain={onCancel} onHistory={onDone} />;

  const samples = (header) => file.columns.find((c) => c.header === header)?.samples.join(" · ");
  const p = file?.proposal;
  const skippedText = file && [file.skipped.title_rows && `${file.skipped.title_rows} title row${file.skipped.title_rows > 1 ? "s" : ""}`, file.skipped.footer_rows && `${file.skipped.footer_rows} total row${file.skipped.footer_rows > 1 ? "s" : ""}`].filter(Boolean).join(" and ");

  return (
    <Panel title="Upload a sales export" sub={file ? `${file.filename} · ${fmt.int(file.row_count)} rows${skippedText ? ` · skipped ${skippedText}` : ""}` : "CSV or Excel (.xlsx), from any POS"} right={<button className="text-xs muted hover:text-white" onClick={onCancel}>Cancel</button>}>
      {!file ? (
        <>
          <label className="block border border-dashed border-white/15 rounded-xl p-10 text-center cursor-pointer hover:border-[var(--line-gold)]" data-testid="pos-csv-drop">
            <Upload className="mx-auto text-[var(--gold)]" size={22} />
            <p className="text-sm mt-3">{busy ? "Reading the file…" : "Choose a .csv or .xlsx file"}</p>
            <input type="file" accept=".csv,.txt,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" className="hidden" disabled={busy} onChange={(e) => upload(e.target.files[0])} data-testid="pos-csv-input" />
          </label>
          {err && <p className="text-sm text-[var(--err)] mt-3" role="alert" data-testid="pos-error">{err}</p>}
        </>
      ) : (
        <div className="space-y-5">
          <p className="text-sm text-[var(--text-2)]" data-testid="pos-map-source">
            {p.source === "saved" ? "Recognised this layout from an earlier upload, so the columns are already matched."
              : p.source === "ai" ? `Matched with AI help${p.notes ? `: ${p.notes}` : "."} Please check the matches.`
              : "Columns matched automatically. Check them, then import."}
          </p>
          {!p.date_order_certain && <p className="text-sm text-[var(--warn)]" data-testid="pos-date-order-warning">The dates could be day/month or month/day. Check the date order below.</p>}

          <div>
            <p className="text-xs uppercase tracking-wider muted mb-2">Columns</p>
            <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {file.fields.map(({ key, label, required }) => {
                const conf = mapping[key] && CONFIDENCE[p.confidence[key]];
                return (
                  <label key={key} className="text-xs muted">
                    <span className="flex items-center justify-between gap-2">{label}{required && " *"}{conf && <Pill tone={conf[0]}>{conf[1]}</Pill>}</span>
                    <select className="input mt-1 appearance-none" value={mapping[key] || ""} onChange={(e) => setMapping((m) => ({ ...m, [key]: e.target.value }))} data-testid={`pos-map-${key}`}>
                      <option value="" className="bg-[#111]">— not in file —</option>
                      {file.headers.map((h) => <option key={h} value={h} className="bg-[#111]">{h}</option>)}
                    </select>
                    {mapping[key] && <span className="block mt-1 truncate text-[11px] text-[var(--text-3)]">{samples(mapping[key])}</span>}
                  </label>
                );
              })}
            </div>
          </div>

          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3 items-end">
            <label className="text-xs muted">Dates are written
              <select className="input mt-1 appearance-none" value={opts.date_order} onChange={(e) => setOpts({ ...opts, date_order: e.target.value })} data-testid="pos-date-order">
                {DATE_ORDERS.map(([v, l]) => <option key={v} value={v} className="bg-[#111]">{l}</option>)}
              </select>
            </label>
            <label className="text-xs muted">Each row is
              <select className="input mt-1 appearance-none" value={opts.row_shape} onChange={(e) => setOpts({ ...opts, row_shape: e.target.value })} data-testid="pos-row-shape">
                <option value="bills" className="bg-[#111]">A whole bill</option>
                <option value="items" className="bg-[#111]">One item (group into bills)</option>
              </select>
            </label>
            <label className="text-xs muted">Date for rows without one<input type="date" className="input mt-1" max={today()} value={opts.default_date} onChange={(e) => setOpts({ ...opts, default_date: e.target.value })} data-testid="pos-default-date" /></label>
            <OutletSelect outlets={outlets} value={opts.outlet_id} onChange={(v) => setOpts({ ...opts, outlet_id: v })} />
            <label className="flex items-center gap-2 text-sm cursor-pointer"><input type="checkbox" className="accent-[var(--gold)] h-4 w-4" checked={opts.create_customers} onChange={(e) => setOpts({ ...opts, create_customers: e.target.checked })} data-testid="pos-create-customers" />Add new customers from phone, email or POS customer ID</label>
          </div>

          <div data-testid="pos-preview">
            <p className="text-xs uppercase tracking-wider muted mb-2">Preview {checking && <span className="normal-case tracking-normal">· checking…</span>}</p>
            {preview && (
              <>
                <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2 text-sm">
                  {[["Bills to import", fmt.int(preview.imported)], ["Revenue", money(preview.revenue)], ["New customers", fmt.int(preview.customers_created)], ["Customers matched", fmt.int(preview.customers_matched)], ["Already imported", fmt.int(preview.duplicates)], ["Rows with problems", fmt.int(preview.error_count)]].map(([k, v]) => (
                    <div key={k} className="card-2 p-3"><p className="text-[10px] uppercase tracking-wider muted">{k}</p><p className="font-semibold num mt-1">{v}</p></div>
                  ))}
                </div>
                {preview.sample.length > 0 && (
                  <div className="mt-3">
                    <Table testId="pos-csv-preview" cols={["Date & time", "Bill", "Customer", "Items", "Paid by", "Amount"]}
                      rows={preview.sample.map((b) => ({ cells: [when(b.visited_at), b.bill_ref || "—", b.customer || "—", b.items || "—", b.payment_method || "—", money(b.amount)] }))} />
                  </div>
                )}
                {preview.errors.length > 0 && <ul className="text-xs text-[var(--err)] mt-3 space-y-0.5 max-h-32 overflow-y-auto">{preview.errors.slice(0, 20).map((e) => <li key={e.row}>Row {e.row}: {e.message}</li>)}</ul>}
                {preview.warnings.length > 0 && <ul className="text-xs text-[var(--warn)] mt-2 space-y-0.5 max-h-24 overflow-y-auto">{preview.warnings.slice(0, 10).map((w) => <li key={w.row}>Row {w.row}: {w.message}</li>)}</ul>}
              </>
            )}
          </div>

          {err && <p className="text-sm text-[var(--err)]" role="alert" data-testid="pos-error">{err}</p>}
          <div className="flex gap-2">
            <button className="btn-gold btn-md" disabled={busy || checking || !preview || preview.imported === 0} onClick={doImport} data-testid="pos-csv-import-btn">
              {busy ? "Importing…" : preview ? `Import ${fmt.int(preview.imported)} bill${preview.imported === 1 ? "" : "s"}` : "Import"}
            </button>
            <button className="btn-ghost btn-md" onClick={() => { setFile(null); setPreview(null); setErr(""); }}>Choose another file</button>
          </div>
        </div>
      )}
    </Panel>
  );
};

const PhotoImport = ({ outlets, onCancel, onDone }) => {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [ex, setEx] = useState(null); // extraction
  const [bills, setBills] = useState([]);
  const [date, setDate] = useState(today());
  const [outletId, setOutletId] = useState("");
  const [result, setResult] = useState(null);
  const [savedSummary, setSavedSummary] = useState(false);

  const read = async (f) => {
    if (!f) return;
    setBusy(true); setErr("");
    const form = new FormData();
    form.append("file", f);
    try {
      const r = await api.post("/pos/photo", form);
      setEx(r.data);
      setBills(r.data.bills.map((b) => ({ ...b, amount: b.amount ?? "", party_size: b.party_size ?? "" })));
      if (r.data.business_date) setDate(r.data.business_date);
    } catch (e) { setErr(apiError(e, "Couldn't read the photo.")); }
    finally { setBusy(false); }
  };

  const setBill = (i, k) => (e) => setBills((bs) => bs.map((b, j) => (j === i ? { ...b, [k]: e.target.value } : b)));
  const importBills = async () => {
    setBusy(true); setErr("");
    try {
      const r = await api.post("/pos/imports", { kind: "photo", filename: "Photo", default_date: date, day_first: false, outlet_id: outletId || null, rows: bills });
      setResult(r.data);
    } catch (e) { setErr(apiError(e)); }
    finally { setBusy(false); }
  };

  if (result) return <ImportResult result={result} onAgain={onCancel} onHistory={onDone} />;

  return (
    <Panel title="Snap a photo" sub="Bill list, receipt or end-of-day report" right={<button className="text-xs muted hover:text-white" onClick={onCancel}>Cancel</button>}>
      {!ex ? (
        <>
          <label className="block border border-dashed border-white/15 rounded-xl p-10 text-center cursor-pointer hover:border-[var(--line-gold)]" data-testid="pos-photo-drop">
            <Camera className="mx-auto text-[var(--gold)]" size={22} />
            <p className="text-sm mt-3">{busy ? "Reading the photo… this can take up to a minute" : "Take or choose a photo"}</p>
            <p className="text-xs muted mt-1">Flat, well lit, the whole page in frame</p>
            <input type="file" accept="image/*" capture="environment" className="hidden" disabled={busy} onChange={(e) => read(e.target.files[0])} data-testid="pos-photo-input" />
          </label>
          {err && <p className="text-sm text-[var(--err)] mt-3" role="alert" data-testid="pos-error">{err}</p>}
        </>
      ) : (
        <div className="space-y-5">
          <div className="flex items-center gap-2 flex-wrap">
            <Pill tone="gold">{{ bill_list: "Bill list", receipt: "Receipt", daily_summary: "End-of-day report", unreadable: "Couldn't read" }[ex.document_type]}</Pill>
            {ex.notes && <span className="text-xs text-[var(--warn)]">{ex.notes}</span>}
          </div>
          <div className="grid sm:grid-cols-3 gap-3">
            <label className="text-xs muted">Trading date<input type="date" className="input mt-1" max={today()} value={date} onChange={(e) => setDate(e.target.value)} data-testid="pos-photo-date" /></label>
            <OutletSelect outlets={outlets} value={outletId} onChange={setOutletId} />
          </div>
          {bills.length > 0 && (
            <div>
              <p className="text-xs uppercase tracking-wider muted mb-2">Check the bills we read ({bills.length})</p>
              <div className="space-y-2" data-testid="pos-photo-bills">
                {bills.map((b, i) => (
                  <div key={i} className="grid grid-cols-[1fr_1fr_1fr_1fr_auto] gap-2">
                    <input className="input h-9 text-xs" placeholder="Time" value={b.time || ""} onChange={setBill(i, "time")} />
                    <input className="input h-9 text-xs" placeholder="Bill no." value={b.bill_no || ""} onChange={setBill(i, "bill_no")} />
                    <input className="input h-9 text-xs num" placeholder="Amount" value={b.amount} onChange={setBill(i, "amount")} />
                    <input className="input h-9 text-xs" placeholder="Phone" value={b.phone || ""} onChange={setBill(i, "phone")} />
                    <button className="p-2 muted hover:text-[var(--err)]" onClick={() => setBills((bs) => bs.filter((_, j) => j !== i))} aria-label="Remove bill"><Trash2 size={14} /></button>
                  </div>
                ))}
              </div>
              <button className="btn-gold btn-md mt-4" disabled={busy} onClick={importBills} data-testid="pos-photo-import-btn">{busy ? "Saving…" : `Save ${bills.length} bill${bills.length === 1 ? "" : "s"}`}</button>
            </div>
          )}
          {(ex.summary || ex.document_type === "daily_summary") && (
            savedSummary
              ? <p className="text-sm text-[var(--ok)] flex items-center gap-2"><Check size={14} /> Day totals saved</p>
              : <DayTotalsForm outlets={[]} outletId={outletId} date={date} initial={ex.summary} source="photo" onSaved={() => setSavedSummary(true)} />
          )}
          {ex.document_type === "unreadable" && <p className="text-sm muted">We couldn't find POS sales in this photo. Try again with the whole report in frame and good light.</p>}
          {err && <p className="text-sm text-[var(--err)]" role="alert" data-testid="pos-error">{err}</p>}
          <button className="btn-ghost btn-sm" onClick={() => { setEx(null); setBills([]); setErr(""); }}>Use another photo</button>
        </div>
      )}
    </Panel>
  );
};

const DayTotalsForm = ({ outlets, outletId: fixedOutlet, date: fixedDate, initial, source = "manual", onSaved }) => {
  const [f, setF] = useState(() => ({
    business_date: fixedDate || today(), outlet_id: fixedOutlet || "",
    gross_sales: initial?.gross_sales ?? "", bill_count: initial?.bill_count ?? "", covers: initial?.covers ?? "",
  }));
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e.target.value }));
  const num = (v) => (v === "" ? null : Number(v));

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setMsg(null);
    try {
      await api.put("/pos/daily-summaries", {
        business_date: fixedDate || f.business_date, outlet_id: (fixedOutlet ?? f.outlet_id) || null, source,
        gross_sales: Number(f.gross_sales), bill_count: num(f.bill_count), covers: num(f.covers),
      });
      setMsg({ ok: true, text: `Saved totals for ${dayLabel(fixedDate || f.business_date)}` });
      onSaved?.();
    } catch (ex) { setMsg({ ok: false, text: apiError(ex) }); }
    finally { setBusy(false); }
  };

  return (
    <form onSubmit={submit} className="card p-5" data-testid="pos-day-totals">
      <p className="font-semibold">Day totals</p>
      <p className="text-xs muted mt-1">{source === "photo" ? "Totals read from the report. Check them, then save." : "No export? Type in a day's totals from your end-of-day report."}</p>
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 mt-4">
        {!fixedDate && <label className="text-xs muted">Date<input type="date" className="input mt-1" max={today()} value={f.business_date} onChange={set("business_date")} required data-testid="pos-day-date" /></label>}
        <label className="text-xs muted">Sales (S$)<input type="number" min="0" step="0.01" className="input mt-1 num" value={f.gross_sales} onChange={set("gross_sales")} required data-testid="pos-day-sales" /></label>
        <label className="text-xs muted">Bills<input type="number" min="0" className="input mt-1 num" value={f.bill_count} onChange={set("bill_count")} data-testid="pos-day-bills" /></label>
        <label className="text-xs muted">Covers / pax<input type="number" min="0" className="input mt-1 num" value={f.covers} onChange={set("covers")} /></label>
        {outlets.length > 1 && <OutletSelect outlets={outlets} value={f.outlet_id} onChange={(v) => setF((x) => ({ ...x, outlet_id: v }))} />}
      </div>
      <div className="flex items-center gap-3 mt-4">
        <button className="btn-gold btn-sm" disabled={busy} data-testid="pos-day-save">{busy ? "Saving…" : "Save day totals"}</button>
        {msg && <span className={`text-xs ${msg.ok ? "text-[var(--ok)]" : "text-[var(--err)]"}`} role="status">{msg.text}</span>}
      </div>
    </form>
  );
};

const ImportResult = ({ result: r, onAgain, onHistory }) => (
  <Panel title={r.imported ? `Imported ${fmt.int(r.imported)} bill${r.imported === 1 ? "" : "s"}` : "Nothing new to import"} sub={`${fmt.int(r.rows_total)} rows checked`} testId="pos-result">
    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-sm">
      {[["Revenue", money(r.revenue)], ["Already imported", fmt.int(r.duplicates)], ["Customers matched", fmt.int(r.customers_matched)], ["New customers", fmt.int(r.customers_created)]].map(([k, v]) => (
        <div key={k} className="card-2 p-3"><p className="text-[10px] uppercase tracking-wider muted">{k}</p><p className="font-semibold num mt-1">{v}</p></div>
      ))}
    </div>
    {r.error_count > 0 && (
      <div className="mt-4">
        <p className="text-sm text-[var(--err)]">{fmt.int(r.error_count)} row{r.error_count === 1 ? "" : "s"} skipped</p>
        <ul className="text-xs muted mt-1 space-y-0.5 max-h-40 overflow-y-auto">{r.errors.map((e) => <li key={e.row}>Row {e.row}: {e.message}</li>)}</ul>
      </div>
    )}
    {r.warnings.length > 0 && <ul className="text-xs text-[var(--warn)] mt-3 space-y-0.5 max-h-32 overflow-y-auto">{r.warnings.map((w) => <li key={w.row}>Row {w.row}: {w.message}</li>)}</ul>}
    <div className="flex gap-2 mt-5">
      <button className="btn-gold btn-sm" onClick={onAgain} data-testid="pos-import-again">Import more</button>
      <button className="btn-ghost btn-sm" onClick={onHistory}>View history</button>
    </div>
  </Panel>
);

// --- History tab --------------------------------------------------------------

const History = () => {
  const d = useDemo();
  const [imports, setImports] = useState(null);
  const [days, setDays] = useState(null);
  const [err, setErr] = useState("");
  const canUndo = ["owner", "manager"].includes(d.user?.role);

  const load = () => {
    api.get("/pos/imports").then((r) => setImports(r.data)).catch((ex) => setErr(apiError(ex)));
    api.get("/pos/daily-summaries").then((r) => setDays(r.data)).catch((ex) => setErr(apiError(ex)));
  };
  useEffect(load, []);

  const undo = async (imp) => {
    if (!window.confirm(`Undo this import? Its ${imp.imported_count} visit${imp.imported_count === 1 ? "" : "s"} (${money(imp.revenue)}) will be removed. Customers it added are kept.`)) return;
    try {
      await api.delete(`/pos/imports/${imp.id}`);
      d.notify("Import undone");
      load();
    } catch (ex) { setErr(apiError(ex)); }
  };

  const range = (a, b) => (!a ? "—" : dayLabel(a) === dayLabel(b) ? dayLabel(a) : `${dayLabel(a)} – ${dayLabel(b)}`);

  return (
    <div className="space-y-4">
      {err && <p className="text-sm text-[var(--err)]" role="alert">{err}</p>}
      <Panel title="Imports" sub="Bills brought in from your POS">
        {imports === null ? <p className="text-sm muted">Loading…</p> : imports.length === 0 ? <Empty text="No imports yet." /> : (
          <Table testId="pos-imports-table" cols={["Imported", "Source", "Sales dates", "Bills", "Revenue", "Skipped", "Customers", ""]}
            rows={imports.map((i) => ({ raw: i, cells: [
              fmtDateTime(i.created_at, { year: undefined }),
              <span>{i.kind === "photo" ? "Photo" : i.filename || "CSV"}<span className="muted text-xs"> · {i.outlet_name}</span></span>,
              range(i.first_visit_at, i.last_visit_at), fmt.int(i.imported_count), money(i.revenue),
              i.duplicate_count + i.error_count ? `${i.duplicate_count} dup · ${i.error_count} err` : "—",
              `${i.customers_matched} matched · ${i.customers_created} new`,
              canUndo ? <button className="text-xs text-[var(--err)] hover:underline inline-flex items-center gap-1" onClick={() => undo(i)} data-testid="pos-undo-btn"><Undo2 size={12} /> Undo</button> : null,
            ] }))}
            mobileCard={(r) => <div className="flex items-center justify-between"><div><p className="font-medium">{fmt.int(r.raw.imported_count)} bills · {money(r.raw.revenue)}</p><p className="text-xs muted">{range(r.raw.first_visit_at, r.raw.last_visit_at)} · {r.raw.kind === "photo" ? "Photo" : "CSV"}</p></div>{canUndo && <button className="text-xs text-[var(--err)]" onClick={() => undo(r.raw)}>Undo</button>}</div>} />
        )}
      </Panel>
      <Panel title="Day totals" sub="From end-of-day reports">
        {days === null ? <p className="text-sm muted">Loading…</p> : days.length === 0 ? <Empty text="No day totals yet." /> : (
          <Table testId="pos-days-table" cols={["Date", "Outlet", "Sales", "Bills", "Covers", "Source"]}
            rows={days.map((s) => ({ cells: [dayLabel(s.business_date), s.outlet_name, money(s.gross_sales), s.bill_count ?? "—", s.covers ?? "—", s.source === "photo" ? "Photo" : "Typed in"] }))} />
        )}
      </Panel>
    </div>
  );
};

// --- Integrations tab ---------------------------------------------------------

const Integrations = () => {
  const [list, setList] = useState(null);
  const [err, setErr] = useState("");
  const busy = useRef(false);
  useEffect(() => { api.get("/pos/integrations").then((r) => setList(r.data)).catch((ex) => setErr(apiError(ex))); }, []);

  const request = async (p) => {
    if (busy.current) return;
    busy.current = true;
    try {
      const r = await api.post(`/pos/integrations/${p.id}/request`, {});
      setList((l) => l.map((x) => (x.id === p.id ? r.data : x)));
    } catch (ex) { setErr(apiError(ex)); }
    finally { busy.current = false; }
  };

  return (
    <div className="space-y-4">
      <p className="text-sm text-[var(--text-2)] max-w-2xl">Square connects directly under Automatic. For other POS systems, request a direct connection so we know which to build next; meanwhile an emailed report or a daily file link works with any POS.</p>
      {err && <p className="text-sm text-[var(--err)]" role="alert">{err}</p>}
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3" data-testid="pos-integrations">
        {(list || []).map((p) => (
          <div key={p.id} className="card p-5 flex flex-col">
            <div className="flex items-center justify-between"><p className="font-semibold flex items-center gap-2"><Plug size={15} className="text-[var(--gold)]" />{p.name}</p><Pill>Not connected</Pill></div>
            <p className="text-xs muted mt-2 flex-1">{p.description}</p>
            {p.requested_at
              ? <p className="text-xs text-[var(--ok)] mt-4 flex items-center gap-1.5"><Check size={13} /> Requested {dayLabel(p.requested_at)}</p>
              : <button className="btn-ghost btn-sm mt-4 self-start" onClick={() => request(p)} data-testid={`pos-request-${p.id}`}>Request this integration</button>}
          </div>
        ))}
      </div>
    </div>
  );
};
