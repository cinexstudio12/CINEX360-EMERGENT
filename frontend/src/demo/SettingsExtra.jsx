import { useEffect, useState } from "react";
import { ArrowRight } from "lucide-react";
import { useDemo } from "./DemoContext";
import { Empty, Kpi, Panel, Pill, Table } from "./ui";
import { api, apiError } from "@/lib/api";
import { fmtDateTime } from "@/lib/time";

// Settings tabs for the growth workspace: modes and guardrails, credits, the activity log and the profile.

export const Modes = () => {
  const d = useDemo();
  const owner = d.user.role === "owner";
  const [s, setS] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { api.get("/autonomy").then((r) => setS(r.data)).catch(() => setS(false)); }, []);
  if (s === null) return <Empty text="Loading…" />;
  if (s === false) return <Empty text="Couldn't load settings." />;
  const save = async () => {
    setErr("");
    try {
      const { actions, ...body } = s;
      setS((await api.put("/autonomy", { ...body, max_discount_pct: Number(s.max_discount_pct), max_discount_amount: Number(s.max_discount_amount),
        max_messages_per_week: Number(s.max_messages_per_week) })).data);
      d.notify("Saved");
    } catch (ex) { setErr(apiError(ex)); }
  };
  const field = (k, label, suffix) => (
    <label className="block"><span className="text-xs muted">{label}</span>
      <div className="flex items-center gap-2 mt-1"><input className="input num" type="number" min="0" disabled={!owner} value={s[k]} onChange={(e) => setS({ ...s, [k]: e.target.value })} data-testid={`guard-${k}`} /><span className="muted text-xs">{suffix}</span></div></label>
  );
  return (
    <div className="space-y-6" data-testid="settings-modes">
      <Panel title="How Cinex360 works for you">
        <div className="grid sm:grid-cols-2 gap-3">
          {[["advisor", "Advisor", "Cinex360 suggests. Nothing is sent or posted until you approve it."],
            ["copilot", "Co-pilot", "Cinex360 does the jobs you switch on below by itself, within your guardrails. Everything else still waits for you."]].map(([m, t, text]) => (
            <button key={m} disabled={!owner} onClick={() => setS({ ...s, mode: m })} className={`card-2 p-4 text-left ${s.mode === m ? "border-[var(--gold)]" : ""}`} data-testid={`mode-${m}`}>
              <p className="font-semibold">{t} {s.mode === m && <Pill tone="gold">on</Pill>}</p><p className="text-xs muted mt-1">{text}</p>
            </button>
          ))}
        </div>
        {s.mode === "copilot" && (
          <div className="mt-5 space-y-2" data-testid="mode-auto">
            <p className="text-xs muted">Co-pilot may do these without asking:</p>
            {Object.entries(s.actions).map(([k, label]) => (
              <label key={k} className="flex items-center gap-2 text-sm"><input type="checkbox" disabled={!owner} checked={!!s.auto[k]} onChange={(e) => setS({ ...s, auto: { ...s.auto, [k]: e.target.checked } })} data-testid={`auto-${k}`} /> {label}</label>
            ))}
          </div>
        )}
      </Panel>
      <Panel title="Guardrails" sub="Limits that apply to everything, even what you approve yourself.">
        <div className="grid sm:grid-cols-3 gap-3 text-sm">
          {field("max_discount_pct", "Largest % discount", "%")}
          {field("max_discount_amount", "Largest S$ discount", "S$")}
          {field("max_messages_per_week", "Campaign messages per week", "messages")}
        </div>
        <label className="flex items-center gap-2 text-sm mt-4"><input type="checkbox" disabled={!owner} checked={s.email_digest} onChange={(e) => setS({ ...s, email_digest: e.target.checked })} /> Email me today's actions each morning</label>
        {err && <p className="text-sm text-[var(--err)] mt-3" role="alert">{err}</p>}
        {owner ? <button className="btn-gold btn-md mt-5" onClick={save} data-testid="modes-save">Save</button> : <p className="text-xs muted mt-4">Only the owner can change these.</p>}
      </Panel>
    </div>
  );
};

export const Credits = () => {
  const [c, setC] = useState(null);
  useEffect(() => { api.get("/credits").then((r) => setC(r.data)).catch(() => setC(false)); }, []);
  if (c === null) return <Empty text="Loading…" />;
  if (c === false) return <Empty text="Couldn't load credits." />;
  return (
    <div className="space-y-6" data-testid="settings-credits">
      <div className="grid grid-cols-2 gap-3"><Kpi label="Credits left" value={c.balance} testId="credits-balance" /><Kpi label="Added each month" value={c.monthly_allowance} /></div>
      <Panel title="What uses credits">
        <ul className="text-sm space-y-1">{c.prices.map((p) => <li key={p.action} className="flex justify-between max-w-sm"><span>{p.label}</span><span className="muted">{p.credits ? `${p.credits} credit${p.credits > 1 ? "s" : ""}` : "included"}</span></li>)}</ul>
        <p className="text-xs muted mt-4">Need more? Buying credits online is coming; until then, ask Cinex360 to add some.</p>
      </Panel>
      <Panel title="History">
        <Table testId="credits-table" cols={["When", "What", "Change", "Balance"]}
               rows={c.entries.map((e) => ({ cells: [fmtDateTime(e.created_at), e.note || e.kind, <span className={e.delta < 0 ? "text-[var(--warn)]" : "text-[var(--ok)]"}>{e.delta > 0 ? "+" : ""}{e.delta}</span>, e.balance_after] }))} />
      </Panel>
    </div>
  );
};

export const Activity = () => {
  const [rows, setRows] = useState(null);
  useEffect(() => { api.get("/audit", { params: { limit: 200 } }).then((r) => setRows(r.data)).catch(() => setRows([])); }, []);
  if (rows === null) return <Empty text="Loading…" />;
  return (
    <Panel title="Activity log" sub="Everything approved, sent, posted, blocked or changed, and by whom." testId="settings-activity">
      {rows.length === 0 ? <Empty text="Nothing yet." /> : (
        <Table testId="audit-table" cols={["When", "Who", "What"]}
               rows={rows.map((e) => ({ cells: [fmtDateTime(e.created_at), e.actor === "ai" ? <Pill tone="gold">Co-pilot</Pill> : e.actor === "system" ? <Pill>Cinex360</Pill> : e.user || "—", e.summary] }))} />
      )}
    </Panel>
  );
};

export const Profile = () => {
  const d = useDemo();
  const [p, setP] = useState(null);
  useEffect(() => { api.get("/onboarding").then((r) => setP(r.data)).catch(() => setP(false)); }, []);
  if (!p) return <Empty text={p === false ? "Couldn't load your profile." : "Loading…"} />;
  const pr = p.profile;
  const rows = [["Cuisine", (pr.cuisine_tags || []).join(", ")], ["Signature dishes", (pr.signature_dishes || []).join(", ")],
    ["Customers", (pr.audience || []).join(", ").replace(/_/g, " ")], ["Goals", (pr.goals || []).join(", ").replace(/_/g, " ")],
    ["Voice", pr.brand_voice], ["Instagram", pr.instagram_handle && `@${pr.instagram_handle}`]];
  return (
    <Panel title="Your restaurant profile" sub="From the onboarding interview. It shapes suggestions and drafts." testId="settings-profile">
      <dl className="text-sm space-y-2">{rows.map(([k, v]) => <div key={k} className="flex gap-4"><dt className="w-36 muted">{k}</dt><dd>{v || "—"}</dd></div>)}</dl>
      <button className="btn-ghost btn-md mt-5" onClick={() => d.go("onboarding")} data-testid="profile-edit">{p.completed ? "Edit answers" : "Finish the interview"} <ArrowRight size={14} /></button>
    </Panel>
  );
};
