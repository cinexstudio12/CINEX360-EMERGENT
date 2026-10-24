import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Check, Circle } from "lucide-react";
import { useDemo } from "./DemoContext";
import { Kpi, Panel, Pill } from "./ui";
import { fmt } from "@/services";
import { api } from "@/lib/api";

// Signed-in workspace screens. Only real data from the API appears here;
// the populated sample business lives in the demo tour (/demo).

// Modules that run on real data in the workspace; the rest show <ComingSoon />
export const LIVE_MODULES = ["home", "pos", "customers", "settings"];

const SOON = {
  orders: "Orders from your POS and delivery platforms will appear here once a POS integration is connected. Until then, bring bills in from POS → Import.",
  marketing: "Campaigns to your customers over WhatsApp, SMS and email, with the revenue each one brings back.",
  social: "Plan and schedule posts for Instagram and Facebook.",
  ads: "Meta and Google ad spend pulled in daily, with return on spend per campaign.",
  reviews: "Google and delivery-app reviews in one place, with suggested replies.",
  menu: "Which dishes earn the most and which to promote, from item-level POS data.",
  inventory: "Stock levels and alerts, once item-level POS data is connected.",
  analytics: "Revenue, customer and marketing reports across your outlets.",
  competitors: "How nearby competitors are rated and priced.",
  integrations: "Connections to delivery platforms, ad accounts and messaging. POS connections are under POS → Integrations.",
  ai: "Ask questions about your business in plain English, answered from your own data.",
};

export const ComingSoon = ({ id, label }) => (
  <div className="space-y-6" data-testid="coming-soon">
    <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">{label}</h1></div>
    <Panel title="Coming soon" right={<Pill>Not live yet</Pill>}>
      <p className="text-sm text-[var(--text-2)] max-w-xl leading-relaxed">{SOON[id] || "This part of Cinex360 isn't live yet."}</p>
      <p className="text-sm muted mt-3">There's no data here yet, so nothing is shown. To see how it will work, open it in the demo tour.</p>
      <Link to={`/demo?m=${id}`} className="btn-ghost btn-md mt-6" data-testid="coming-soon-demo-link">See {label} in the demo tour <ArrowRight size={16} /></Link>
    </Panel>
  </div>
);

export const WorkspaceHome = () => {
  const d = useDemo();
  const [summary, setSummary] = useState(null);
  const [imports, setImports] = useState(null);

  useEffect(() => {
    api.get("/customers/summary").then((r) => setSummary(r.data)).catch(() => setSummary(false));
    api.get("/pos/imports").then((r) => setImports(r.data)).catch(() => setImports(false));
  }, []);

  const money = (n) => (n == null ? "—" : fmt.money(n, n % 1 ? 2 : 0));
  const steps = [
    { done: summary && summary.total > 0, title: "Add your first customer", text: "Start your customer list from the counter or a sign-up form.", go: () => d.go("customers") },
    { done: imports && imports.length > 0, title: "Import sales from your POS", text: "Upload a CSV export or snap a photo of your end-of-day report.", go: () => d.go("pos") },
  ];

  return (
    <div className="space-y-6" data-testid="workspace-home">
      <div>
        <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight" data-testid="home-greeting">{d.greeting}</h1>
        <p className="text-sm muted mt-1">Here's how {d.business} is doing.</p>
      </div>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Kpi label="Customers" value={summary ? fmt.int(summary.total) : "—"} testId="ws-kpi-customers" />
        <Kpi label="Returning rate" value={summary?.returning_rate != null ? `${summary.returning_rate}%` : "—"} />
        <Kpi label="Avg lifetime spend" value={summary ? money(summary.avg_lifetime_spend) : "—"} />
        <Kpi label="At risk (30d+)" value={summary ? fmt.int(summary.at_risk) : "—"} />
      </div>
      <Panel title="Get started" sub="Your dashboard fills in as real data comes in">
        <ul className="space-y-2" data-testid="ws-checklist">
          {steps.map((s) => (
            <li key={s.title}>
              <button onClick={s.go} className="w-full card-2 p-4 flex items-center gap-4 text-left hover:border-[var(--line-gold)] transition-colors">
                {s.done ? <Check size={18} className="text-[var(--ok)] shrink-0" /> : <Circle size={18} className="muted shrink-0" />}
                <span className="flex-1"><span className={`font-semibold ${s.done ? "line-through muted" : ""}`}>{s.title}</span><span className="block text-xs muted mt-0.5">{s.text}</span></span>
                <ArrowRight size={16} className="muted" />
              </button>
            </li>
          ))}
          <li>
            <Link to="/demo" className="w-full card-2 p-4 flex items-center gap-4 hover:border-[var(--line-gold)] transition-colors" data-testid="ws-demo-link">
              <Circle size={18} className="muted shrink-0" />
              <span className="flex-1"><span className="font-semibold">Take the demo tour</span><span className="block text-xs muted mt-0.5">See every module with a sample restaurant's data.</span></span>
              <ArrowRight size={16} className="muted" />
            </Link>
          </li>
        </ul>
      </Panel>
    </div>
  );
};

export const WorkspaceSettings = () => {
  const d = useDemo();
  const [outlets, setOutlets] = useState(null);
  useEffect(() => { api.get("/outlets").then((r) => setOutlets(r.data)).catch(() => setOutlets([])); }, []);
  const u = d.user;
  return (
    <div className="space-y-6" data-testid="workspace-settings">
      <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Settings</h1><p className="text-sm muted mt-1">Your account and outlets.</p></div>
      <div className="grid lg:grid-cols-2 gap-4">
        <Panel title="Account">
          <ul className="text-sm space-y-3">
            {[["Name", u.full_name], ["Email", u.email], ["Role", u.role[0].toUpperCase() + u.role.slice(1)], ["Business", u.business.name], ["Currency", "SGD"], ["Timezone", "Asia/Singapore"]].map(([k, v]) => (
              <li key={k} className="flex justify-between gap-4 border-b border-white/[0.06] pb-2"><span className="muted">{k}</span><span className="text-right">{v}</span></li>
            ))}
          </ul>
        </Panel>
        <Panel title="Outlets" sub="Visits and imports are recorded per outlet">
          {outlets === null ? <p className="text-sm muted">Loading…</p> : (
            <ul className="text-sm space-y-2" data-testid="ws-outlets">{outlets.map((o) => <li key={o.id} className="card-2 px-4 py-3 flex justify-between"><span>{o.name}</span><Pill tone="ok">Active</Pill></li>)}</ul>
          )}
          <p className="text-xs muted mt-4">Adding more outlets and inviting staff is coming soon.</p>
        </Panel>
      </div>
    </div>
  );
};
