import { useCallback, useEffect, useState } from "react";
import { Trash2, Upload } from "lucide-react";
import { useDemo } from "../DemoContext";
import { Empty, Kpi, Panel, Seg, Table } from "../ui";
import { api, apiError } from "@/lib/api";
import { fmtDate, todayInBusiness } from "@/lib/time";

// Ad spend against the customers ads brought in, matched by the tag on the ad's link.

const PLATFORMS = [["meta", "Meta (Facebook/Instagram)"], ["google", "Google"], ["tiktok", "TikTok"], ["other", "Other"]];
const money = (n) => (n == null ? "—" : `S$${Number(n).toLocaleString("en-SG", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`);

const AdsLive = () => {
  const d = useDemo();
  const [days, setDays] = useState(30);
  const [s, setS] = useState(null);
  const [spend, setSpend] = useState(null);
  const load = useCallback(() => {
    api.get("/ads/summary", { params: { days } }).then((x) => setS(x.data)).catch(() => setS(false));
    api.get("/ads/spend", { params: { days: 90 } }).then((x) => setSpend(x.data)).catch(() => setSpend([]));
  }, [days]);
  useEffect(load, [load]);
  const remove = async (id) => { await api.delete(`/ads/spend/${id}`); load(); };

  return (
    <div className="space-y-6" data-testid="ads-live">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Ads</h1><p className="text-sm muted mt-1">What each new customer from your ads cost, and what they've spent since.</p></div>
        <Seg options={[[7, "7 days"], [30, "30 days"], [90, "90 days"]]} value={days} onChange={setDays} testId="ads-days" />
      </div>
      {s && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <Kpi label="Ad spend" value={money(s.total.spend)} testId="ads-spend" />
          <Kpi label="New customers from ads" value={s.total.new_customers} testId="ads-new" />
          <Kpi label="Cost per new customer" value={money(s.total.cost_per_new_customer)} testId="ads-cpa" />
          <Kpi label="Their spend so far" value={money(s.total.their_spend)} />
        </div>
      )}
      <Panel title="By ad campaign" sub="New customers are those who signed up through a link with the same tag (Capture → QR codes → tag).">
        {!s ? <Empty text="Loading…" /> : s.rows.length === 0 ? <Empty text="No ad spend yet. Import an export from Meta or Google below." /> : (
          <Table testId="ads-table" cols={["Platform", "Tag", "Spend", "Clicks", "New customers", "Cost each", "Their spend", "Return"]}
                 rows={s.rows.map((r) => ({ cells: [r.platform, r.ref || "—", money(r.spend), r.clicks ?? "—", r.new_customers, money(r.cost_per_new_customer), money(r.their_spend), r.return_on_spend != null ? `${r.return_on_spend}×` : "—"] }))} />
        )}
        {s && Object.keys(s.untracked_tags).length > 0 && (
          <p className="text-xs muted mt-3">Sign-ups with tags that have no ad spend: {Object.entries(s.untracked_tags).map(([k, n]) => `${k} (${n})`).join(", ")}. Free posts, or ads not imported yet.</p>
        )}
      </Panel>
      <div className="grid lg:grid-cols-2 gap-6">
        <ImportPanel onDone={() => { load(); d.notify("Ad spend imported"); }} />
        <AddPanel onDone={() => { load(); d.notify("Saved"); }} />
      </div>
      <Panel title="Spend recorded (90 days)">
        {!spend ? <Empty text="Loading…" /> : spend.length === 0 ? <Empty text="Nothing yet." /> : (
          <Table testId="spend-table" cols={["Date", "Platform", "Campaign", "Tag", "Amount", ""]}
                 rows={spend.map((x) => ({ cells: [fmtDate(x.spend_date), x.platform, x.campaign_name || "—", x.ref || "—", money(x.amount),
                   <button className="p-1.5 rounded hover:bg-white/5" onClick={() => remove(x.id)} aria-label="Delete"><Trash2 size={14} /></button>] }))} />
        )}
      </Panel>
    </div>
  );
};

const ImportPanel = ({ onDone }) => {
  const [platform, setPlatform] = useState("meta");
  const [file, setFile] = useState(null);
  const [res, setRes] = useState(null);
  const [err, setErr] = useState("");
  const upload = async () => {
    if (!file) return;
    setErr(""); setRes(null);
    const fd = new FormData();
    fd.append("file", file);
    try { const r = await api.post("/ads/spend/import", fd, { params: { platform } }); setRes(r.data); onDone(); } catch (ex) { setErr(apiError(ex)); }
  };
  return (
    <Panel title="Import an ads export" sub="Meta Ads Manager or Google Ads, broken down by day, as CSV. Campaign names become tags (e.g. 'IG Oct' → ig_oct).">
      <div className="space-y-3">
        <select className="input" value={platform} onChange={(e) => setPlatform(e.target.value)} data-testid="ads-import-platform">
          {PLATFORMS.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <input type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files[0])} className="text-sm" data-testid="ads-import-file" />
        <button className="btn-gold btn-md" onClick={upload} disabled={!file} data-testid="ads-import-btn"><Upload size={15} /> Import</button>
        {res && <p className="text-sm text-[var(--ok)]" data-testid="ads-import-result">{res.rows} rows, {money(res.total)} imported.{res.problems.length ? ` ${res.problems.length} rows skipped.` : ""}</p>}
        {err && <p className="text-sm text-[var(--err)]">{err}</p>}
      </div>
    </Panel>
  );
};

const AddPanel = ({ onDone }) => {
  const [f, setF] = useState({ platform: "meta", spend_date: todayInBusiness(), amount: "", ref: "", campaign_name: "" });
  const [err, setErr] = useState("");
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const save = async (e) => {
    e.preventDefault(); setErr("");
    try { await api.post("/ads/spend", { ...f, amount: Number(f.amount), ref: f.ref || null, campaign_name: f.campaign_name || null }); setF({ ...f, amount: "" }); onDone(); }
    catch (ex) { setErr(apiError(ex)); }
  };
  return (
    <Panel title="Add spend by hand">
      <form onSubmit={save} className="grid grid-cols-2 gap-3">
        <select className="input" value={f.platform} onChange={set("platform")}>{PLATFORMS.map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <input className="input" type="date" value={f.spend_date} onChange={set("spend_date")} required />
        <input className="input num" type="number" step="0.01" min="0" placeholder="Amount (S$)" value={f.amount} onChange={set("amount")} required data-testid="ads-add-amount" />
        <input className="input" placeholder="Tag on the ad link, e.g. ig_oct" value={f.ref} onChange={set("ref")} data-testid="ads-add-ref" />
        <input className="input col-span-2" placeholder="Campaign name (optional)" value={f.campaign_name} onChange={set("campaign_name")} />
        {err && <p className="col-span-2 text-sm text-[var(--err)]">{err}</p>}
        <button className="btn-ghost btn-md col-span-2" data-testid="ads-add-btn">Save</button>
      </form>
    </Panel>
  );
};

export default AdsLive;
