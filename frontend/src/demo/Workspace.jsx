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
export const LIVE_MODULES = ["home", "counter", "customers", "capture", "marketing", "analytics", "ads", "pos", "inventory", "integrations", "settings"];

const SOON = {
  marketing: "Campaigns to your customers over WhatsApp, SMS and email, and vouchers that show the revenue each campaign brings back.",
  ads: "Meta and Google ad spend pulled in daily, with the cost of each new customer and the return on spend.",
  analytics: "Revenue, visits, returning customers and marketing results across your outlets, from your own data.",
  integrations: "Connections to ad accounts, messaging and delivery platforms. POS connections are under POS → Integrations.",
};

export const ComingSoon = ({ id, label, staffOnly }) => staffOnly ? (
  <div className="space-y-6" data-testid="pos-staff-blocked">
    <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">{label}</h1></div>
    <Panel title="Not available for your role"><p className="text-sm text-[var(--text-2)]">Only owners and managers can use {label}. Ask the owner if you need access.</p></Panel>
  </div>
) : (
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
  const [capture, setCapture] = useState(null);
  const [campaigns, setCampaigns] = useState(null);
  const manager = ["owner", "manager"].includes(d.user?.role);

  useEffect(() => {
    api.get("/customers/summary").then((r) => setSummary(r.data)).catch(() => setSummary(false));
    if (!manager) return;
    api.get("/pos/imports").then((r) => setImports(r.data)).catch(() => setImports(false));
    api.get("/capture/summary").then((r) => setCapture(r.data)).catch(() => setCapture(false));
    api.get("/campaigns").then((r) => setCampaigns(r.data)).catch(() => setCampaigns(false));
  }, [manager]);

  const money = (n) => (n == null ? "—" : fmt.money(n, n % 1 ? 2 : 0));
  const steps = [
    { done: summary && summary.total > 0, title: "Add your first customer", text: "Start your customer list from the counter or a sign-up form.", go: () => d.go("customers") },
    ...(manager ? [
      { done: capture && capture.vouchers_issued > 0, title: "Put a sign-up QR code on your tables", text: "Customers scan it for 10% off their next visit, and join your list.", go: () => d.go("capture") },
      { done: campaigns && campaigns.some((c) => c.last_run_at), title: "Switch on a win-back campaign", text: "Customers you haven't seen for 30 days get an offer to come back, automatically.", go: () => d.go("marketing") },
      { done: imports && imports.length > 0, title: "Import sales from your POS", text: "Upload a CSV export or snap a photo of your end-of-day report.", go: () => d.go("pos") },
    ] : [
      { done: false, title: "Record visits at the counter", text: "Type the customer's number and bill amount, and redeem their vouchers.", go: () => d.go("counter") },
    ]),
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

export { WorkspaceSettings } from "./WorkspaceSettings";

// Shown at the top of the workspace until the signed-in user confirms their email
// Shown instead of the workspace modules until the email is confirmed, when the server requires it
export const ConfirmEmailFirst = () => (
  <div className="space-y-6" data-testid="confirm-email-first">
    <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Confirm your email to get started</h1></div>
    <Panel>
      <p className="text-sm text-[var(--text-2)] max-w-xl leading-relaxed">Open the link we emailed you to unlock your workspace. It keeps your customers' data safe by making sure this account really belongs to you.</p>
      <p className="text-sm muted mt-3">Can't find it? Check your spam folder, or use "Resend email" above.</p>
    </Panel>
  </div>
);

export const VerifyBanner = () => {
  const d = useDemo();
  const [state, setState] = useState("idle");
  const [msg, setMsg] = useState("");
  if (!d.user || d.user.email_verified) return null;
  const resend = async () => {
    setState("sending");
    try {
      await api.post("/auth/resend-verification");
      setState("sent"); setMsg(`Sent to ${d.user.email}.`);
    } catch (ex) {
      setState("idle"); setMsg(ex?.response?.data?.detail || "Couldn't send it. Try again.");
    }
  };
  return (
    <div className="mb-6 card-2 border-[var(--line-gold)] px-4 py-3 flex items-center justify-between gap-3 flex-wrap text-sm" role="status" data-testid="verify-banner">
      <span>Please confirm your email address. We sent a link to <span className="text-white">{d.user.email}</span>.{msg && <span className="muted"> {msg}</span>}</span>
      <button className="btn-ghost btn-sm" disabled={state !== "idle"} onClick={resend} data-testid="verify-resend">{state === "sending" ? "Sending…" : state === "sent" ? "Sent" : "Resend email"}</button>
    </div>
  );
};
