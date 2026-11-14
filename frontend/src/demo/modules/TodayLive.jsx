import { useCallback, useEffect, useState } from "react";
import { ArrowRight, Check, ChevronDown, ChevronUp, Pencil, SkipForward, Sparkles } from "lucide-react";
import { useDemo } from "../DemoContext";
import { Empty, Panel, Pill } from "../ui";
import { api, apiError } from "@/lib/api";

// Today: the Growth Score with its evidence, and up to three actions to approve, edit or skip.

export const scoreTone = (s) => (s == null ? "muted" : s >= 70 ? "ok" : s >= 45 ? "gold" : "warn");
export const scoreWord = (s) => (s == null ? "Not enough data yet" : s >= 70 ? "Strong" : s >= 45 ? "Growing" : "Needs attention");
const STATUS = { not_connected: "Not connected", low_data: "Not enough data" };
// Where "Edit" takes the owner for each kind of action
export const editTarget = (a) => ({
  festival_post: ["content", "posts"], content_post: ["content", "posts"], review_reply: ["reviews", null],
  winback: ["diners", "campaigns"], quiet_offer: ["diners", "campaigns"], navigate: [a.payload?.module, a.payload?.tab],
}[a.kind] || ["today", null]);

const TodayLive = () => {
  const d = useDemo();
  const [data, setData] = useState(null);
  const [growth, setGrowth] = useState(null);
  const [busy, setBusy] = useState(null);
  const [err, setErr] = useState({});
  const load = useCallback(() => {
    api.get("/today").then((r) => setData(r.data)).catch(() => setData(false));
    api.get("/growth").then((r) => setGrowth(r.data)).catch(() => setGrowth(false));
  }, []);
  useEffect(load, [load]);

  const act = async (a, verb) => {
    setBusy(a.id); setErr((e) => ({ ...e, [a.id]: "" }));
    try {
      const r = (await api.post(`/today/${a.id}/${verb}`, verb === "skip" ? {} : undefined)).data;
      if (verb === "approve" && a.kind === "navigate") { const [m, t] = editTarget(a); d.go(m, t); return; }
      d.notify(verb === "approve" ? "Done" : "Skipped");
      load();
      return r;
    } catch (ex) { setErr((e) => ({ ...e, [a.id]: apiError(ex) })); }
    finally { setBusy(null); }
  };

  const pending = data ? data.items.filter((a) => a.status === "pending") : [];
  const finished = data ? data.items.filter((a) => a.status !== "pending") : [];
  return (
    <div className="space-y-6" data-testid="today-live">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight" data-testid="home-greeting">{d.greeting}</h1>
          <p className="text-sm muted mt-1">Here's what will help {d.business} most today.</p>
        </div>
        {data && <Pill tone={data.mode === "copilot" ? "gold" : "muted"}>{data.mode === "copilot" ? "Co-pilot" : "Advisor"} mode</Pill>}
      </div>

      <GrowthCard g={growth} />

      <Panel title="Today's actions" sub={pending.length ? "Approve does it for you, within your guardrails. Edit opens it first." : undefined}>
        {data === null ? <Empty text="Loading…" /> : data === false ? <Empty text="Couldn't load today's actions." /> : (
          <div className="space-y-3" data-testid="today-actions">
            {pending.length === 0 && <p className="text-sm muted py-4">You're all done for today. New suggestions appear tomorrow morning.</p>}
            {pending.map((a) => (
              <div key={a.id} className="card-2 p-4 sm:p-5" data-testid={`today-action-${a.kind}`}>
                <p className="font-semibold">{a.title}</p>
                <p className="text-sm text-[var(--text-2)] mt-1">{a.reason}</p>
                {a.evidence?.length > 0 && <ul className="mt-2 text-xs muted space-y-0.5">{a.evidence.map((e) => <li key={e}>• {e}</li>)}</ul>}
                {a.payload?.preview && <div className="mt-3 rounded-lg bg-white/[0.03] border border-white/[0.06] p-3 text-sm whitespace-pre-wrap" data-testid="today-preview">{a.payload.preview}</div>}
                {err[a.id] && <p className="text-sm text-[var(--err)] mt-2" role="alert">{err[a.id]}</p>}
                <div className="flex gap-2 mt-4 flex-wrap">
                  <button className="btn-gold btn-sm" disabled={busy === a.id} onClick={() => act(a, "approve")} data-testid="today-approve">
                    <Check size={14} /> {a.kind === "navigate" ? "Do it" : "Approve"}
                  </button>
                  {a.kind !== "navigate" && <button className="btn-ghost btn-sm" onClick={() => { const [m, t] = editTarget(a); d.go(m, t); }} data-testid="today-edit"><Pencil size={14} /> Edit</button>}
                  <button className="btn-ghost btn-sm" disabled={busy === a.id} onClick={() => act(a, "skip")} data-testid="today-skip"><SkipForward size={14} /> Skip</button>
                </div>
              </div>
            ))}
            {finished.length > 0 && (
              <div className="pt-2 space-y-1.5" data-testid="today-finished">
                {finished.map((a) => (
                  <p key={a.id} className="text-sm muted flex items-center gap-2">
                    {a.status === "skipped" ? <SkipForward size={14} /> : <Check size={14} className="text-[var(--ok)]" />}
                    <span className={a.status === "skipped" ? "line-through" : ""}>{a.title}</span>
                    {a.status === "done" && <Pill tone="gold"><Sparkles size={10} className="mr-1" />Co-pilot</Pill>}
                  </p>
                ))}
              </div>
            )}
          </div>
        )}
      </Panel>
    </div>
  );
};

const GrowthCard = ({ g }) => {
  const d = useDemo();
  const [open, setOpen] = useState(false);
  if (g === null) return <Panel><Empty text="Working out your Growth Score…" /></Panel>;
  if (g === false) return null;
  const change = g.score != null && g.previous_week != null ? g.score - g.previous_week : null;
  return (
    <Panel testId="growth-card">
      <div className="flex items-center gap-5 flex-wrap">
        <div className={`w-24 h-24 rounded-full border-4 grid place-items-center shrink-0 ${g.score == null ? "border-white/10" : g.score >= 70 ? "border-[var(--ok)]" : g.score >= 45 ? "border-[var(--gold)]" : "border-[var(--warn)]"}`}>
          <span className="text-3xl font-extrabold num" data-testid="growth-score">{g.score ?? "—"}</span>
        </div>
        <div className="flex-1 min-w-[200px]">
          <p className="text-xs muted uppercase tracking-wider">Growth Score</p>
          <p className="text-lg font-bold">{scoreWord(g.score)}{change != null && change !== 0 && <span className={`text-sm ml-2 ${change > 0 ? "text-[var(--ok)]" : "text-[var(--warn)]"}`}>{change > 0 ? "+" : ""}{change} this week</span>}</p>
          <p className="text-xs muted mt-1">Based on {Math.round(g.confidence * 100)}% of the picture. {g.confidence < 1 && "Connect more of your data to complete it."}</p>
        </div>
        <button className="btn-ghost btn-sm" onClick={() => setOpen((o) => !o)} data-testid="growth-toggle">{open ? <ChevronUp size={14} /> : <ChevronDown size={14} />} Why this score</button>
      </div>
      {open && (
        <div className="mt-5 grid sm:grid-cols-2 gap-3" data-testid="growth-parts">
          {g.parts.map((p) => (
            <div key={p.key} className="card-2 p-4">
              <div className="flex items-center justify-between gap-2">
                <p className="font-semibold text-sm">{p.label}</p>
                {p.score != null ? <Pill tone={scoreTone(p.score)}>{p.score}</Pill> : <Pill>{STATUS[p.status] || "No data"}</Pill>}
              </div>
              <ul className="text-xs muted mt-2 space-y-0.5">{p.evidence.map((e) => <li key={e}>{e}</li>)}</ul>
              {p.action && <button className="text-xs text-[var(--gold)] mt-3 inline-flex items-center gap-1" onClick={() => d.go(p.action.module, p.action.tab)}>{p.action.label} <ArrowRight size={12} /></button>}
            </div>
          ))}
        </div>
      )}
    </Panel>
  );
};

export default TodayLive;
