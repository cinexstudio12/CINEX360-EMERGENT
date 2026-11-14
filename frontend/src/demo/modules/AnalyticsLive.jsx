import { useEffect, useState } from "react";
import { Mail } from "lucide-react";
import { useDemo } from "../DemoContext";
import { BarsChart, TrendChart } from "../Charts";
import { Empty, Kpi, Panel, Seg, Table } from "../ui";
import { PLACEMENT_LABELS } from "./CaptureLive";
import { api, apiError } from "@/lib/api";
import { todayInBusiness } from "@/lib/time";

// Results: the monthly report (what marketing earned), sales over time, and before-and-after comparisons.

const money = (n) => (n == null ? "—" : `S$${Number(n).toLocaleString("en-SG", { maximumFractionDigits: 0 })}`);
const money2 = (n) => (n == null ? "—" : `S$${Number(n).toLocaleString("en-SG", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`);
const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

// The last 12 months as ["2026-10", "October 2026"], newest first
export const recentMonths = (today = todayInBusiness(), n = 12) => {
  let [y, m] = today.split("-").map(Number);
  const out = [];
  for (let i = 0; i < n; i++) {
    out.push([`${y}-${String(m).padStart(2, "0")}`, new Date(Date.UTC(y, m - 1, 1)).toLocaleString("en-SG", { month: "long", year: "numeric", timeZone: "UTC" })]);
    m -= 1;
    if (m === 0) { m = 12; y -= 1; }
  }
  return out;
};

const AnalyticsLive = () => {
  const d = useDemo();
  const tabs = [["report", "Monthly report"], ["overview", "Sales"], ["compare", "Before & after"]];
  const tab = tabs.some(([t]) => t === d.tab) ? d.tab : "report";
  return (
    <div className="space-y-6" data-testid="analytics-live">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Analytics</h1><p className="text-sm muted mt-1">What your marketing earned, in money.</p></div>
        <Seg options={tabs} value={tab} onChange={d.setTab} testId="analytics-tab" />
      </div>
      {tab === "report" && <Report />}
      {tab === "overview" && <Overview />}
      {tab === "compare" && <Compare />}
    </div>
  );
};

const Report = () => {
  const d = useDemo();
  const months = recentMonths();
  const [month, setMonth] = useState(months[0][0]);
  const [r, setR] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { setR(null); api.get("/reports/monthly", { params: { month } }).then((x) => setR(x.data)).catch(() => setR(false)); }, [month]);
  const email = async () => {
    setBusy(true);
    try { const x = (await api.post("/reports/monthly/send", null, { params: { month } })).data; d.notify(`Report emailed to ${x.emailed.join(", ")}`); }
    catch (ex) { d.notify(apiError(ex)); }
    setBusy(false);
  };
  const sources = r ? Object.entries(r.new_customers_by_source).map(([k, n]) => ({ source: PLACEMENT_LABELS[k] || k, n })).sort((a, b) => b.n - a.n) : [];
  return (
    <>
      <div className="flex gap-3 flex-wrap items-center">
        <select className="input w-auto" value={month} onChange={(e) => setMonth(e.target.value)} data-testid="report-month">
          {months.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        {d.user.role === "owner" && <button className="btn-ghost btn-md" onClick={email} disabled={busy} data-testid="report-email"><Mail size={15} /> Email this report</button>}
      </div>
      {r === null ? <Empty text="Loading…" /> : r === false ? <Empty text="Couldn't load the report." /> : (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3" data-testid="report-kpis">
            <Kpi label="New customers" value={r.new_customers} testId="report-new" />
            <Kpi label="Brought back" value={r.brought_back} />
            <Kpi label="Revenue from marketing" value={money(r.marketing_revenue)} testId="report-revenue" />
            <Kpi label="Costs" value={money(r.costs.total)} testId="report-costs" />
            <Kpi label="Return" value={r.return_on_cost != null ? `${r.return_on_cost}×` : "—"} testId="report-return" />
          </div>
          <div className="grid lg:grid-cols-2 gap-6">
            <Panel title="Where new customers came from">
              {sources.length ? <BarsChart data={sources} xKey="source" yKey="n" formatter={(v) => v} /> : <Empty text="No new customers this month." />}
            </Panel>
            <Panel title="Money in and out">
              <dl className="text-sm space-y-2">
                {[["Vouchers redeemed", `${Object.values(r.redemptions).reduce((a, x) => a + x.count, 0)} bills, ${money2(r.redemption_revenue)}`],
                  ["Extra visits caused (vs. control groups)", r.extra_visits_caused],
                  ["Message costs", money2(r.costs.messages)], ["Discounts given", money2(r.costs.discounts)], ["Ad spend", money2(r.costs.ads)],
                  ["Sales recorded", `${money2(r.sales)} over ${r.sales_days} days`], ["Returning customers", r.returning_customers]].map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-4 border-b border-white/[0.05] pb-2"><dt className="muted">{k}</dt><dd className="num text-right">{v}</dd></div>
                ))}
              </dl>
            </Panel>
          </div>
          <Panel title="Campaigns this month">
            {r.campaigns.length ? (
              <Table testId="report-campaigns" cols={["Campaign", "Sent", "Came back", "vs. held back", "Revenue", "Cost", "Return"]}
                     rows={r.campaigns.map((c) => ({ cells: [c.name, c.recipients, `${c.returned} (${Math.round((c.return_rate || 0) * 100)}%)`,
                       c.has_control ? `${Math.round((c.control_return_rate || 0) * 100)}%` : "—", money2(c.revenue_caused), money2(c.cost), c.return_on_cost != null ? `${c.return_on_cost}×` : "—"] }))} />
            ) : <Empty text="No campaigns sent this month." />}
            {r.notes.map((n) => <p key={n} className="text-xs muted mt-3">{n}</p>)}
          </Panel>
          {d.user.role === "owner" && <ReportSettings />}
        </>
      )}
    </>
  );
};

const ReportSettings = () => {
  const d = useDemo();
  const [s, setS] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { api.get("/reports/settings").then((x) => setS({ ...x.data, email_to: x.data.email_to.join(", "), whatsapp_to: x.data.whatsapp_to || "" })); }, []);
  if (!s) return null;
  const save = async () => {
    setErr("");
    try {
      await api.put("/reports/settings", { auto_send: s.auto_send, email_to: s.email_to.split(",").map((x) => x.trim()).filter(Boolean), whatsapp_to: s.whatsapp_to || null });
      d.notify("Report settings saved");
    } catch (ex) { setErr(apiError(ex)); }
  };
  return (
    <Panel title="Monthly email" sub="On the 1st of each month, last month's report goes to the owners and anyone added here (e.g. your agency).">
      <div className="grid sm:grid-cols-2 gap-3 text-sm">
        <label className="flex items-center gap-2 sm:col-span-2"><input type="checkbox" checked={s.auto_send} onChange={(e) => setS({ ...s, auto_send: e.target.checked })} data-testid="report-auto" /> Send automatically</label>
        <label className="block"><span className="text-xs muted">Also email (comma separated)</span><input className="input mt-1" value={s.email_to} onChange={(e) => setS({ ...s, email_to: e.target.value })} data-testid="report-email-to" /></label>
        <label className="block"><span className="text-xs muted">WhatsApp a summary to (optional)</span><input className="input mt-1" value={s.whatsapp_to} onChange={(e) => setS({ ...s, whatsapp_to: e.target.value })} /></label>
      </div>
      {err && <p className="text-sm text-[var(--err)] mt-3">{err}</p>}
      <button className="btn-ghost btn-md mt-4" onClick={save} data-testid="report-settings-save">Save</button>
    </Panel>
  );
};

const Overview = () => {
  const [days, setDays] = useState(30);
  const [o, setO] = useState(null);
  useEffect(() => { api.get("/analytics/overview", { params: { days } }).then((x) => setO(x.data)).catch(() => setO(false)); }, [days]);
  return (
    <>
      <Seg options={[[7, "7 days"], [30, "30 days"], [90, "90 days"]]} value={days} onChange={setDays} testId="overview-days" />
      {!o ? <Empty text={o === false ? "Couldn't load sales." : "Loading…"} /> : (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <Kpi label="Sales" value={money(o.sales)} testId="overview-sales" />
            <Kpi label="vs. previous period" value={o.change_pct != null ? `${o.change_pct > 0 ? "+" : ""}${o.change_pct}%` : "—"} />
            <Kpi label="Bills recorded" value={o.visits} />
            <Kpi label="Average bill" value={money2(o.avg_bill)} />
          </div>
          <Panel title="Daily sales" sub="From POS imports, day totals and the counter">
            <TrendChart data={o.series.map((x) => ({ day: x.date.slice(5), revenue: x.sales }))} />
          </Panel>
          <Panel title="Average sales by weekday">
            <BarsChart data={o.by_weekday.map((x) => ({ day: DAYS[x.day], sales: x.avg_sales || 0 }))} xKey="day" yKey="sales" />
          </Panel>
        </>
      )}
    </>
  );
};

const Compare = () => {
  const [campaignsList, setCampaigns] = useState([]);
  const [f, setF] = useState({ campaign_id: "", start: "", weeks: 4, days: [], hour_from: "", hour_to: "" });
  const [r, setR] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { api.get("/campaigns").then((x) => setCampaigns(x.data.filter((c) => c.last_run_at))).catch(() => {}); }, []);
  const run = async () => {
    setErr("");
    const params = f.campaign_id ? { campaign_id: f.campaign_id, weeks: f.weeks } : {
      start: f.start, weeks: f.weeks, days: f.days.length ? f.days.join(",") : undefined,
      hour_from: f.hour_from === "" ? undefined : f.hour_from, hour_to: f.hour_to === "" ? undefined : f.hour_to,
    };
    try { setR((await api.get("/results/before-after", { params })).data); } catch (ex) { setR(null); setErr(apiError(ex)); }
  };
  return (
    <Panel title="Before and after" sub="Average daily sales before and after a date, e.g. when a campaign started. Only days with sales data count.">
      <div className="grid sm:grid-cols-3 gap-3 text-sm">
        <label className="block sm:col-span-3"><span className="text-xs muted">A campaign (uses its first send date and its voucher's days and hours)</span>
          <select className="input mt-1" value={f.campaign_id} onChange={(e) => setF({ ...f, campaign_id: e.target.value })} data-testid="compare-campaign">
            <option value="">Or pick a date below</option>
            {campaignsList.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </label>
        {!f.campaign_id && (
          <>
            <label className="block"><span className="text-xs muted">Start date</span><input className="input mt-1" type="date" value={f.start} onChange={(e) => setF({ ...f, start: e.target.value })} data-testid="compare-start" /></label>
            <label className="block"><span className="text-xs muted">From hour (optional)</span><input className="input mt-1 num" type="number" min="0" max="23" value={f.hour_from} onChange={(e) => setF({ ...f, hour_from: e.target.value })} /></label>
            <label className="block"><span className="text-xs muted">To hour</span><input className="input mt-1 num" type="number" min="1" max="24" value={f.hour_to} onChange={(e) => setF({ ...f, hour_to: e.target.value })} /></label>
            <div className="sm:col-span-3 flex flex-wrap gap-2">
              {DAYS.map((dn, i) => {
                const on = f.days.includes(i);
                return <button type="button" key={dn} onClick={() => setF({ ...f, days: on ? f.days.filter((x) => x !== i) : [...f.days, i] })} className={`rounded-full px-3 py-1 text-xs border ${on ? "bg-[var(--gold)] text-black border-[var(--gold)]" : "border-white/15 text-[var(--text-2)]"}`}>{dn}</button>;
              })}
            </div>
          </>
        )}
        <label className="block"><span className="text-xs muted">Weeks each side</span><input className="input mt-1 num" type="number" min="1" max="26" value={f.weeks} onChange={(e) => setF({ ...f, weeks: Number(e.target.value) })} /></label>
      </div>
      <button className="btn-gold btn-md mt-4" onClick={run} data-testid="compare-run">Compare</button>
      {err && <p className="text-sm text-[var(--err)] mt-3" data-testid="compare-error">{err}</p>}
      {r && (
        <div className="mt-5 grid grid-cols-3 gap-3" data-testid="compare-result">
          <Kpi label={`Before (${r.before_days} days)`} value={money2(r.before_avg)} />
          <Kpi label={`After (${r.after_days} days)`} value={money2(r.after_avg)} />
          <Kpi label="Change" value={r.change_pct != null ? `${r.change_pct > 0 ? "+" : ""}${r.change_pct}%` : "—"} testId="compare-change" />
          <p className="col-span-3 text-xs muted">{r.note}</p>
        </div>
      )}
    </Panel>
  );
};

export default AnalyticsLive;
