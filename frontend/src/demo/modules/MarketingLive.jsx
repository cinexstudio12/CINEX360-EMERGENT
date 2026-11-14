import { useCallback, useEffect, useState } from "react";
import { ArrowLeft, Copy, Pause, Play, Plus, Send, Trash2 } from "lucide-react";
import { useDemo } from "../DemoContext";
import { Empty, Kpi, Modal, Panel, Pill, Table } from "../ui";
import { OfferFields } from "./CaptureLive";
import { api, apiError } from "@/lib/api";
import { fmtDate, fmtDateTime } from "@/lib/time";

// Campaigns: ready-made offers sent to customers who agreed to hear from the restaurant,
// with a random control group so results show what the campaign really caused.

const SEGMENTS = ["New", "Regular", "VIP", "At Risk", "Lost"];
const CHANNEL = { whatsapp: "WhatsApp", sms: "SMS", email: "Email" };
const STATUS_TONE = { draft: "muted", active: "ok", paused: "warn", ended: "gold" };
const money = (n) => (n == null ? "—" : `S$${Number(n).toLocaleString("en-SG", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`);
const pct = (n) => (n == null ? "—" : `${Math.round(n * 1000) / 10}%`);
const times = (n) => (n == null ? "—" : `${n}×`);

// Plain-language summary of who a campaign reaches
export const describeAudience = (a = {}) => {
  const parts = [];
  if (a.segments?.length) parts.push(`${a.segments.join(" / ")} customers`);
  if (a.inactive_days) parts.push(`no visit for ${a.inactive_days}+ days${a.max_inactive_days ? ` (up to ${a.max_inactive_days})` : ""}`);
  if (a.active_within_days) parts.push(`visited in the last ${a.active_within_days} days`);
  if (a.birthday_within_days != null) parts.push(`birthday in the next ${a.birthday_within_days} days`);
  if (a.signed_up_within_days) parts.push(`joined in the last ${a.signed_up_within_days} days`);
  if (a.min_visits != null) parts.push(`${a.min_visits}+ visits`);
  if (a.min_spent != null) parts.push(`spent S$${a.min_spent}+`);
  if (a.tags?.length) parts.push(`tagged ${a.tags.join(", ")}`);
  if (a.exclude_welcomed) parts.push("not yet welcomed");
  return parts.length ? parts.join(", ") : "All customers";
};

const MarketingLive = () => {
  const [view, setView] = useState({ page: "list" });
  return (
    <div className="space-y-6" data-testid="marketing-live">
      {view.page === "list" && <List open={(id) => setView({ page: "detail", id })} />}
      {view.page === "detail" && <Detail id={view.id} back={() => setView({ page: "list" })} open={(id) => setView({ page: "detail", id })} />}
    </div>
  );
};

// --- List and templates --------------------------------------------------------------

const List = ({ open }) => {
  const [rows, setRows] = useState(null);
  const [picking, setPicking] = useState(false);
  useEffect(() => { api.get("/campaigns").then((r) => setRows(r.data)).catch(() => setRows([])); }, []);
  return (
    <>
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Marketing</h1><p className="text-sm muted mt-1">Bring customers back, and see the money each campaign earns.</p></div>
        <button className="btn-gold btn-md" onClick={() => setPicking(true)} data-testid="campaign-new"><Plus size={16} /> New campaign</button>
      </div>
      <Panel title="Campaigns">
        {rows === null ? <Empty text="Loading…" /> : rows.length === 0 ? (
          <div className="py-8 text-center">
            <p className="text-sm muted">No campaigns yet. Start with a ready-made one: it takes a minute.</p>
            <button className="btn-ghost btn-md mt-4" onClick={() => setPicking(true)}>Choose a campaign</button>
          </div>
        ) : (
          <Table testId="campaign-table" cols={["Campaign", "Status", "Channel", "Sent", "Redeemed", "Revenue", "Cost", "Return"]} onRow={(r) => open(r.id)}
                 rows={rows.map((c) => ({ raw: c, cells: [
                   <span className="font-semibold">{c.name}{c.automatic && <span className="block text-[11px] muted font-normal">Runs daily</span>}</span>,
                   <Pill tone={STATUS_TONE[c.status]}>{c.status === "active" ? "on" : c.status}</Pill>, CHANNEL[c.channel],
                   c.results.recipients, c.results.vouchers_redeemed, money(c.results.revenue_caused), money(c.results.cost), times(c.results.return_on_cost),
                 ] }))} />
        )}
      </Panel>
      <Templates open={picking} onClose={() => setPicking(false)} onCreated={open} />
    </>
  );
};

const Templates = ({ open, onClose, onCreated }) => {
  const [list, setList] = useState([]);
  const [err, setErr] = useState("");
  useEffect(() => { if (open) api.get("/campaigns/templates").then((r) => setList(r.data)).catch(() => setList([])); }, [open]);
  const pick = async (kind) => {
    try { onCreated((await api.post("/campaigns", { kind, overrides: {} })).data.id); onClose(); } catch (ex) { setErr(apiError(ex)); }
  };
  return (
    <Modal open={open} onClose={onClose} title="Choose a campaign" wide testId="campaign-templates">
      <div className="grid sm:grid-cols-2 gap-3">
        {list.map((t) => (
          <button key={t.kind} onClick={() => pick(t.kind)} className="card-2 p-4 text-left hover:border-[var(--line-gold)]" data-testid={`template-${t.kind}`}>
            <p className="font-semibold text-sm">{t.name}</p>
            <p className="text-xs muted mt-1 leading-relaxed">{t.description}</p>
            {t.offer && <p className="text-xs text-[var(--gold)] mt-2">{t.offer.title}</p>}
          </button>
        ))}
      </div>
      {err && <p className="text-sm text-[var(--err)] mt-3">{err}</p>}
    </Modal>
  );
};

// --- Detail: edit, preview, send, results ------------------------------------------------

const Detail = ({ id, back, open }) => {
  const d = useDemo();
  const [c, setC] = useState(null);
  const [draft, setDraft] = useState(null);
  const [preview, setPreview] = useState(null);
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const load = useCallback(() => api.get(`/campaigns/${id}`).then((r) => { setC(r.data); setDraft(r.data); }), [id]);
  useEffect(() => { load(); }, [load]);
  if (!c) return <Empty text="Loading…" />;

  const editable = c.status !== "ended";
  const set = (k) => (v) => setDraft((x) => ({ ...x, [k]: v }));
  const setAud = (k, num) => (e) => {
    const raw = e.target.value;
    setDraft((x) => ({ ...x, audience: { ...x.audience, [k]: raw === "" ? undefined : num ? Number(raw) : raw } }));
  };
  const body = () => ({
    name: draft.name, channel: draft.channel, audience: draft.audience, offer: draft.offer, message: draft.message,
    whatsapp_template: draft.whatsapp_template || null, control_pct: Number(draft.control_pct), attribution_days: Number(draft.attribution_days),
    automatic: draft.automatic, cooldown_days: Number(draft.cooldown_days),
  });
  const save = async () => {
    setErr("");
    try { const r = await api.put(`/campaigns/${id}`, body()); setC((x) => ({ ...x, ...r.data })); d.notify("Campaign saved"); return true; }
    catch (ex) { setErr(apiError(ex)); return false; }
  };
  const doPreview = async () => {
    if (editable && !(await save())) return;
    try { setPreview((await api.post(`/campaigns/${id}/preview`)).data); } catch (ex) { setErr(apiError(ex)); }
  };
  const send = async () => {
    setBusy(true); setErr("");
    try {
      const r = (await api.post(`/campaigns/${id}/send`)).data;
      d.notify(`Sent to ${r.sent + r.logged} customer${r.sent + r.logged === 1 ? "" : "s"}${r.held_back ? `, ${r.held_back} held back` : ""}`);
      setConfirm(false); setPreview(null); load();
    } catch (ex) { setErr(apiError(ex)); }
    setBusy(false);
  };
  const status = async (s) => { try { await api.post(`/campaigns/${id}/status`, { status: s }); load(); } catch (ex) { setErr(apiError(ex)); } };
  const dup = async () => { const r = await api.post(`/campaigns/${id}/duplicate`); open(r.data.id); };
  const remove = async () => { try { await api.delete(`/campaigns/${id}`); back(); } catch (ex) { setErr(apiError(ex)); } };

  return (
    <>
      <button onClick={back} className="text-sm muted hover:text-white inline-flex items-center gap-1.5" data-testid="campaign-back"><ArrowLeft size={14} /> All campaigns</button>
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight" data-testid="campaign-title">{c.name}</h1>
          <p className="text-sm muted mt-1 flex items-center gap-2"><Pill tone={STATUS_TONE[c.status]}>{c.status === "active" ? "on" : c.status}</Pill>{CHANNEL[c.channel]} · {describeAudience(c.audience)}{c.last_run_at && ` · last sent ${fmtDateTime(c.last_run_at)}`}</p>
        </div>
        <div className="flex gap-2 flex-wrap">
          {c.status === "active" && <button className="btn-ghost btn-sm" onClick={() => status("paused")} data-testid="campaign-pause"><Pause size={14} /> Pause</button>}
          {c.status === "paused" && <button className="btn-ghost btn-sm" onClick={() => status("active")}><Play size={14} /> Switch back on</button>}
          {c.automatic && ["active", "paused"].includes(c.status) && <button className="btn-ghost btn-sm" onClick={() => status("ended")}>End</button>}
          <button className="btn-ghost btn-sm" onClick={dup} data-testid="campaign-duplicate"><Copy size={14} /> Duplicate</button>
          {!c.last_run_at && <button className="btn-ghost btn-sm" onClick={remove} data-testid="campaign-delete"><Trash2 size={14} /> Delete</button>}
        </div>
      </div>

      {c.results.recipients > 0 && <Results c={c} />}

      {editable && draft && (
        <>
          <Panel title="Who gets it" sub="Only customers who agreed to messages on this channel are included.">
            <div className="grid sm:grid-cols-3 gap-3" data-testid="campaign-audience">
              <label className="block sm:col-span-3"><span className="text-xs muted">Campaign name</span><input className="input mt-1" value={draft.name} onChange={(e) => set("name")(e.target.value)} data-testid="campaign-name" /></label>
              <div className="sm:col-span-3">
                <span className="text-xs muted">Segments (none = everyone)</span>
                <div className="flex flex-wrap gap-2 mt-1">
                  {SEGMENTS.map((s) => {
                    const on = draft.audience.segments?.includes(s);
                    const toggle = () => { const segs = on ? draft.audience.segments.filter((x) => x !== s) : [...(draft.audience.segments || []), s]; set("audience")({ ...draft.audience, segments: segs.length ? segs : undefined }); };
                    return <button type="button" key={s} onClick={toggle} className={`rounded-full px-3 py-1 text-xs border ${on ? "bg-[var(--gold)] text-black border-[var(--gold)]" : "border-white/15 text-[var(--text-2)]"}`}>{s}</button>;
                  })}
                </div>
              </div>
              {[["inactive_days", "No visit for at least (days)"], ["max_inactive_days", "…but not longer than (days)"], ["active_within_days", "Visited in the last (days)"],
                ["birthday_within_days", "Birthday in the next (days)"], ["signed_up_within_days", "Joined in the last (days)"], ["min_visits", "At least this many visits"]].map(([k, label]) => (
                <label key={k} className="block"><span className="text-xs muted">{label}</span><input className="input mt-1 num" type="number" min="0" value={draft.audience[k] ?? ""} onChange={setAud(k, true)} data-testid={`aud-${k}`} /></label>
              ))}
              <label className="block sm:col-span-3"><span className="text-xs muted">Tags (comma separated)</span>
                <input className="input mt-1" value={(draft.audience.tags || []).join(", ")} onChange={(e) => { const t = e.target.value.split(",").map((x) => x.trim()).filter(Boolean); set("audience")({ ...draft.audience, tags: t.length ? t : undefined }); }} data-testid="aud-tags" />
              </label>
            </div>
          </Panel>

          <Panel title="The offer" right={<label className="flex items-center gap-2 text-xs"><input type="checkbox" checked={!!draft.offer} onChange={(e) => set("offer")(e.target.checked ? { title: "10% off your next visit", discount_type: "percent", discount_value: 10, expiry_days: 14 } : null)} data-testid="campaign-has-offer" /> Include a voucher</label>}>
            {draft.offer ? <OfferFields value={draft.offer} onChange={set("offer")} testId="campaign-offer" toggle={false} times /> : <p className="text-sm muted">A message without a voucher. Revenue can then only be measured with a control group.</p>}
          </Panel>

          <Panel title="The message" sub="Placeholders: {first_name} {business} {offer} {code} {link} {expiry}. An opt-out line is added automatically.">
            <div className="grid sm:grid-cols-2 gap-3">
              <label className="block"><span className="text-xs muted">Channel</span>
                <select className="input mt-1" value={draft.channel} onChange={(e) => set("channel")(e.target.value)} data-testid="campaign-channel">
                  {Object.entries(CHANNEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              </label>
              {draft.channel === "whatsapp" && <label className="block"><span className="text-xs muted">Approved WhatsApp template name</span><input className="input mt-1" value={draft.whatsapp_template || ""} onChange={(e) => set("whatsapp_template")(e.target.value)} placeholder="e.g. winback_offer_v1" /></label>}
              <label className="block sm:col-span-2"><textarea className="input h-28 py-2" value={draft.message} onChange={(e) => set("message")(e.target.value)} data-testid="campaign-message" /></label>
            </div>
          </Panel>

          <Panel title="Sending and measuring">
            <div className="grid sm:grid-cols-4 gap-3">
              <label className="flex items-center gap-2 text-sm sm:col-span-4"><input type="checkbox" checked={draft.automatic} onChange={(e) => set("automatic")(e.target.checked)} data-testid="campaign-automatic" /> Run automatically every day for newly matching customers</label>
              <label className="block"><span className="text-xs muted">Hold back for comparison (%)</span><input className="input mt-1 num" type="number" min="0" max="50" value={draft.control_pct} onChange={(e) => set("control_pct")(e.target.value)} data-testid="campaign-control" /></label>
              <label className="block"><span className="text-xs muted">Count visits within (days)</span><input className="input mt-1 num" type="number" min="1" max="90" value={draft.attribution_days} onChange={(e) => set("attribution_days")(e.target.value)} /></label>
              <label className="block"><span className="text-xs muted">Don't resend to the same person for (days)</span><input className="input mt-1 num" type="number" min="1" value={draft.cooldown_days} onChange={(e) => set("cooldown_days")(e.target.value)} /></label>
            </div>
            <p className="text-xs muted mt-3 leading-relaxed">A random {draft.control_pct}% of the audience doesn't get the message. Comparing how many of each group come back shows the visits the campaign really caused, not regulars who'd have come anyway. Needs at least 20 customers.</p>
          </Panel>

          {err && <p className="text-sm text-[var(--err)]" role="alert" data-testid="campaign-error">{err}</p>}
          <div className="flex gap-3 flex-wrap">
            <button className="btn-ghost btn-md" onClick={save} data-testid="campaign-save">Save</button>
            <button className="btn-gold btn-md" onClick={doPreview} data-testid="campaign-preview"><Send size={16} /> {c.status === "active" ? "Review and send to new matches" : c.automatic || draft.automatic ? "Review and switch on" : "Review and send"}</button>
          </div>
        </>
      )}
      {!editable && err && <p className="text-sm text-[var(--err)]">{err}</p>}

      <Modal open={!!preview} onClose={() => { setPreview(null); setConfirm(false); }} title="Ready to send?" testId="campaign-preview-modal">
        {preview && (
          <div className="space-y-4 text-sm">
            <div className="grid grid-cols-2 gap-3">
              <Kpi label="Will get it" value={preview.will_send} testId="preview-will-send" />
              <Kpi label="Held back to compare" value={preview.control} />
            </div>
            <p className="muted" data-testid="preview-breakdown">{preview.matched} match the audience · {preview.no_consent} haven't agreed to {CHANNEL[c.channel]} · {preview.no_contact} have no {c.channel === "email" ? "email" : "number"} · {preview.cooling_down} messaged recently</p>
            {preview.control_note && <p className="text-xs text-[var(--warn)]">{preview.control_note}</p>}
            <div className="card-2 p-3 whitespace-pre-wrap text-[13px]" data-testid="preview-message">{preview.sample_message}</div>
            <p className="text-xs muted">Estimated message cost: S${preview.estimated_cost.toFixed(2)}{c.automatic ? " today, then daily for new matches" : ""}.</p>
            {preview.needs_template && <p className="text-xs text-[var(--warn)]">WhatsApp needs an approved template to message customers first. Until WhatsApp is connected, messages are logged, not sent.</p>}
            {err && <p className="text-[var(--err)]">{err}</p>}
            {confirm
              ? <button className="btn-gold btn-md w-full" onClick={send} disabled={busy} data-testid="campaign-confirm-send">{busy ? "Sending…" : `Yes, send to ${preview.will_send}`}</button>
              : <button className="btn-gold btn-md w-full" onClick={() => setConfirm(true)} disabled={!preview.will_send && !c.automatic} data-testid="campaign-send">{c.automatic ? "Switch on and send now" : "Send now"}</button>}
          </div>
        )}
      </Modal>
    </>
  );
};

const Results = ({ c }) => {
  const r = c.results;
  const [rec, setRec] = useState(null);
  const [ba, setBa] = useState(null);
  useEffect(() => {
    api.get(`/campaigns/${c.id}/recipients`).then((x) => setRec(x.data)).catch(() => setRec([]));
    api.get("/results/before-after", { params: { campaign_id: c.id, weeks: 4 } }).then((x) => setBa(x.data)).catch(() => setBa(null));
  }, [c.id]);
  return (
    <>
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3" data-testid="campaign-results">
        <Kpi label="Sent" value={r.recipients} />
        <Kpi label="Came back" value={`${r.returned} (${pct(r.return_rate)})`} testId="result-returned" />
        <Kpi label="Vouchers used" value={`${r.vouchers_redeemed} of ${r.vouchers_issued}`} testId="result-redeemed" />
        <Kpi label="Revenue earned" value={money(r.revenue_caused)} testId="result-revenue" />
        <Kpi label="Return on cost" value={times(r.return_on_cost)} testId="result-return" />
      </div>
      <Panel title="What the campaign caused">
        {r.has_control ? (
          <div className="text-sm space-y-2" data-testid="result-control">
            <p><b>{pct(r.return_rate)}</b> of customers who got it came back, against <b>{pct(r.control_return_rate)}</b> of the {r.control} held back.</p>
            <p>That's about <b>{r.extra_visits}</b> extra visits and <b>{money(r.extra_revenue)}</b> extra revenue{r.confident ? "." : ". The groups are still small, so this could be chance: give it more time or a bigger audience."}</p>
          </div>
        ) : <p className="text-sm text-[var(--text-2)]">No control group (fewer than 20 customers or turned off), so only bills where the voucher was used are counted: {money(r.redemption_revenue)}.</p>}
        <p className="text-xs muted mt-3">Costs: {money(r.message_cost)} messages + {money(r.discounts_given)} discounts. {r.still_measuring && `Still measuring: visits within ${c.attribution_days} days of each message count.`}</p>
        {ba && ba.before_avg != null && (
          <p className="text-xs muted mt-2" data-testid="result-before-after">Average daily sales{ba.hours ? ` ${ba.hours[0]}:00–${ba.hours[1]}:00` : ""}: {money(ba.before_avg)} in the 4 weeks before, {money(ba.after_avg)} since{ba.change_pct != null ? ` (${ba.change_pct > 0 ? "+" : ""}${ba.change_pct}%)` : ""}.</p>
        )}
      </Panel>
      {rec && rec.length > 0 && (
        <Panel title="Recipients">
          <Table testId="recipient-table" cols={["Customer", "Group", "Status", "Sent", "Voucher", "Used"]}
                 rows={rec.map((x) => ({ cells: [x.customer, x.arm === "control" ? "Held back" : "Got it", x.status, fmtDateTime(x.sent_at), x.voucher_code || "—", x.redeemed_at ? fmtDate(x.redeemed_at) : "—"] }))} />
        </Panel>
      )}
    </>
  );
};

export default MarketingLive;
