import { useCallback, useEffect, useState } from "react";
import { Copy, Printer } from "lucide-react";
import QRCode from "qrcode";
import { useDemo } from "../DemoContext";
import { Empty, Kpi, Panel, Pill, Seg, Table } from "../ui";
import { Qr } from "@/components/Qr";
import { api, apiError } from "@/lib/api";
import { fmtDate, fmtDateTime } from "@/lib/time";
import WifiSetup from "./WifiSetup";

// Customer capture: QR codes for tables, receipts and delivery bags, the stamp card,
// feedback, WhatsApp opt-in, and the vouchers and messages they produce.

export const PLACEMENT_LABELS = {
  table: "Table card", counter: "Counter stand", receipt: "Receipt", delivery: "Delivery insert", poster: "Poster / window",
  link: "Link (Instagram, website)", feedback: "Feedback", wifi: "WiFi", whatsapp: "WhatsApp", staff: "Added by staff", other: "Other",
};
const PRINTABLE = ["table", "counter", "receipt", "delivery", "poster", "link"];

export const captureLinks = (origin, slug, ref = "") => {
  const r = ref.trim() ? `&ref=${encodeURIComponent(ref.trim())}` : "";
  return [
    ...PRINTABLE.map((p) => ({ id: p, label: PLACEMENT_LABELS[p], url: `${origin}/join/${slug}?p=${p}${r}`, kind: "join" })),
    { id: "stamp", label: "Stamp card", url: `${origin}/stamp/${slug}`, kind: "stamp" },
    { id: "claim", label: "Receipt: save my visit", url: `${origin}/claim/${slug}`, kind: "claim" },
    { id: "feedback", label: "Feedback", url: `${origin}/feedback/${slug}`, kind: "feedback" },
  ];
};

const CARD_TEXT = {
  join: (s) => s.welcome_offer.enabled ? `Scan for ${s.welcome_offer.title}` : "Scan to join our list",
  stamp: (s) => `Collect stamps: ${s.stamps.target} visits = ${s.stamps.reward.title}`,
  claim: () => "Scan to save this visit and collect a stamp",
  feedback: (s) => s.feedback_reward.enabled ? `Tell us how we did and get ${s.feedback_reward.title}` : "Tell us how we did",
};

const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

// Opens a print-ready A6 card with the QR code, headline and business name
const printCard = async (link, business, settings) => {
  const img = await QRCode.toDataURL(link.url, { margin: 1, width: 600 });
  const w = window.open("", "_blank");
  if (!w) return;
  w.document.write(`<!doctype html><html><head><meta charset="utf-8"><title>${esc(link.label)} - ${esc(business)}</title>
<style>@page{size:A6;margin:0}body{margin:0;font-family:system-ui,sans-serif}.c{width:105mm;height:148mm;box-sizing:border-box;padding:12mm;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center}
h1{font-size:20pt;margin:0 0 6mm}img{width:70mm;height:70mm}p{font-size:11pt;color:#444;margin:6mm 0 0}b{font-size:13pt;letter-spacing:.05em}</style></head>
<body><div class="c"><h1>${esc(CARD_TEXT[link.kind](settings))}</h1><img src="${img}" alt=""><p><b>${esc(business)}</b></p><p style="font-size:8pt">${esc(link.url)}</p></div>
</body></html>`);
  w.document.close();
  // Printed from here rather than by a script inside the card: the site's Content Security Policy blocks inline scripts
  const qr = w.document.querySelector("img");
  if (qr && !qr.complete) qr.onload = () => w.print();
  else w.print();
};

const CaptureLive = () => {
  const d = useDemo();
  const tabs = [["codes", "QR codes"], ["settings", "Offers & settings"], ["wifi", "WiFi"], ["vouchers", "Vouchers"], ["feedback", "Feedback"], ["messages", "Messages"]];
  const tab = tabs.some(([t]) => t === d.tab) ? d.tab : "codes";
  const [data, setData] = useState(null);
  const [summary, setSummary] = useState(null);
  const load = useCallback(() => {
    api.get("/capture/settings").then((r) => setData(r.data)).catch(() => setData(false));
    api.get("/capture/summary").then((r) => setSummary(r.data)).catch(() => setSummary(false));
  }, []);
  useEffect(load, [load]);

  return (
    <div className="space-y-6" data-testid="capture-live">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Capture</h1><p className="text-sm muted mt-1">Turn walk-ins into customers you can reach again.</p></div>
        <Seg options={tabs} value={tab} onChange={d.setTab} testId="capture-tab" />
      </div>
      {summary && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <Kpi label="New customers (30d)" value={summary.new_customers} testId="capture-kpi-new" />
          <Kpi label="Vouchers issued" value={summary.vouchers_issued} />
          <Kpi label="Vouchers redeemed" value={summary.vouchers_redeemed} testId="capture-kpi-redeemed" />
          <Kpi label="Feedback rating" value={summary.feedback.average != null ? `${summary.feedback.average} ★` : "—"} />
        </div>
      )}
      {data === false && <Panel><p className="text-sm">Couldn't load capture settings.</p></Panel>}
      {data && tab === "codes" && <Codes data={data} summary={summary} />}
      {data && tab === "settings" && <Settings data={data} onSaved={(x) => { setData(x); d.notify("Settings saved"); }} />}
      {tab === "wifi" && <WifiSetup />}
      {tab === "vouchers" && <Vouchers />}
      {tab === "feedback" && <FeedbackList />}
      {tab === "messages" && <Messages />}
    </div>
  );
};

const Codes = ({ data, summary }) => {
  const d = useDemo();
  const [ref, setRef] = useState("");
  const links = captureLinks(window.location.origin, data.public_slug, ref);
  const copy = (url) => navigator.clipboard?.writeText(url).then(() => d.notify("Link copied"), () => {});
  const counts = summary?.new_customers_by_placement || {};
  return (
    <>
      <Panel title="Today's stamp code" sub="Customers enter it on the stamp card page. It changes every day and is also on the Counter screen.">
        <p className="text-4xl font-extrabold tracking-[0.3em] num text-[var(--gold)]" data-testid="capture-stamp-code">{data.stamp_code_today}</p>
      </Panel>
      <Panel title="Where customers sign up" sub="Each placement gets its own code, so you can see which one works. Add a tag to track a post or ad.">
        <label className="block max-w-sm mb-5">
          <span className="text-xs muted">Tag for links (optional, e.g. ig_oct or fb_ad1)</span>
          <input className="input mt-1" value={ref} maxLength={80} onChange={(e) => setRef(e.target.value.replace(/[^\w-]/g, ""))} data-testid="capture-ref" />
        </label>
        <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-4" data-testid="capture-codes">
          {links.map((l) => (
            <div key={l.id} className="card-2 p-4 flex gap-4" data-testid={`capture-code-${l.id}`}>
              <Qr value={l.url} size={96} />
              <div className="min-w-0 flex-1">
                <p className="font-semibold text-sm">{l.label}</p>
                {l.kind === "join" && <p className="text-xs muted mt-0.5">{counts[l.id] || 0} sign-ups in 30 days</p>}
                <p className="text-[11px] muted mt-1 break-all" data-testid={`capture-url-${l.id}`}>{l.url}</p>
                <div className="flex gap-2 mt-2">
                  <button className="btn-ghost btn-sm" onClick={() => copy(l.url)}><Copy size={13} /> Copy</button>
                  <button className="btn-ghost btn-sm" onClick={() => printCard(l, d.business, data.settings)} data-testid={`capture-print-${l.id}`}><Printer size={13} /> Print</button>
                </div>
              </div>
            </div>
          ))}
        </div>
      </Panel>
    </>
  );
};

// --- Settings ------------------------------------------------------------------

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export const OfferFields = ({ value, onChange, testId, toggle = true, times = false }) => {
  const set = (k, num) => (e) => onChange({ ...value, [k]: e.target.type === "checkbox" ? e.target.checked : num ? (e.target.value === "" ? null : Number(e.target.value)) : e.target.value });
  return (
    <div className="grid sm:grid-cols-2 gap-3" data-testid={testId}>
      {toggle && <label className="sm:col-span-2 flex items-center gap-2 text-sm"><input type="checkbox" checked={value.enabled} onChange={set("enabled")} data-testid={`${testId}-enabled`} /> Turned on</label>}
      <label className="block sm:col-span-2"><span className="text-xs muted">What the customer sees</span><input className="input mt-1" value={value.title} onChange={set("title")} data-testid={`${testId}-title`} /></label>
      <label className="block"><span className="text-xs muted">Type</span>
        <select className="input mt-1" value={value.discount_type} onChange={set("discount_type")} data-testid={`${testId}-type`}>
          <option value="percent">% off the bill</option><option value="amount">S$ off the bill</option><option value="item">Free item</option>
        </select>
      </label>
      {value.discount_type === "item"
        ? <label className="block"><span className="text-xs muted">Item</span><input className="input mt-1" value={value.item_text || ""} onChange={set("item_text")} /></label>
        : <label className="block"><span className="text-xs muted">{value.discount_type === "percent" ? "Percent off" : "S$ off"}</span><input className="input mt-1 num" type="number" step="0.01" value={value.discount_value ?? ""} onChange={set("discount_value", true)} data-testid={`${testId}-value`} /></label>}
      <label className="block"><span className="text-xs muted">Minimum spend (S$, optional)</span><input className="input mt-1 num" type="number" step="0.01" value={value.min_spend ?? ""} onChange={set("min_spend", true)} /></label>
      <label className="block"><span className="text-xs muted">Valid for (days)</span><input className="input mt-1 num" type="number" min="1" value={value.expiry_days ?? 30} onChange={set("expiry_days", true)} /></label>
      {times && (
        <div className="sm:col-span-2 space-y-2" data-testid={`${testId}-times`}>
          <span className="text-xs muted">Only on these days and hours (optional, for quiet-hours offers)</span>
          <div className="flex flex-wrap gap-2">
            {DAYS.map((d, i) => {
              const on = value.valid_days?.includes(i);
              const toggleDay = () => {
                const days = on ? value.valid_days.filter((x) => x !== i) : [...(value.valid_days || []), i].sort();
                onChange({ ...value, valid_days: days.length ? days : null });
              };
              return <button type="button" key={d} onClick={toggleDay} className={`rounded-full px-3 py-1 text-xs border ${on ? "bg-[var(--gold)] text-black border-[var(--gold)]" : "border-white/15 text-[var(--text-2)]"}`} data-testid={`${testId}-day-${i}`}>{d}</button>;
            })}
          </div>
          <div className="flex items-center gap-2 text-sm">
            <input className="input w-32" type="time" value={value.valid_from || ""} onChange={(e) => onChange({ ...value, valid_from: e.target.value || null })} aria-label="From" />
            <span className="muted">to</span>
            <input className="input w-32" type="time" value={value.valid_to || ""} onChange={(e) => onChange({ ...value, valid_to: e.target.value || null })} aria-label="To" />
          </div>
        </div>
      )}
    </div>
  );
};

const Settings = ({ data, onSaved }) => {
  const [s, setS] = useState(data.settings);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const set = (k) => (v) => setS((x) => ({ ...x, [k]: v }));
  const save = async () => {
    setBusy(true); setErr("");
    try {
      const wa = { ...s.whatsapp, number: s.whatsapp.number || null, phone_number_id: s.whatsapp.phone_number_id || null };
      onSaved((await api.put("/capture/settings", { ...s, whatsapp: wa })).data);
    } catch (ex) { setErr(apiError(ex)); }
    setBusy(false);
  };
  return (
    <div className="space-y-6" data-testid="capture-settings">
      <Panel title="Welcome offer" sub="Given once to each new customer who signs up."><OfferFields value={s.welcome_offer} onChange={set("welcome_offer")} testId="welcome" /></Panel>
      <Panel title="Marketing consent wording" sub="Shown next to the unticked WhatsApp / SMS / Email boxes. {business} becomes your business name.">
        <textarea className="input h-20 py-2" value={s.consent_text} onChange={(e) => set("consent_text")(e.target.value)} data-testid="consent-text" />
      </Panel>
      <Panel title="Stamp card">
        <div className="space-y-3">
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={s.stamps.enabled} onChange={(e) => set("stamps")({ ...s.stamps, enabled: e.target.checked })} /> Turned on</label>
          <label className="block max-w-[200px]"><span className="text-xs muted">Stamps for a reward</span><input className="input mt-1 num" type="number" min="2" max="20" value={s.stamps.target} onChange={(e) => set("stamps")({ ...s.stamps, target: Number(e.target.value) })} data-testid="stamps-target" /></label>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={s.stamps.claim_gives_stamp} onChange={(e) => set("stamps")({ ...s.stamps, claim_gives_stamp: e.target.checked })} /> Saving a receipt gives a stamp</label>
          <p className="text-xs muted pt-2">Reward</p>
          <OfferFields value={s.stamps.reward} onChange={(r) => set("stamps")({ ...s.stamps, reward: r })} testId="stamp-reward" toggle={false} />
        </div>
      </Panel>
      <Panel title="Feedback reward" sub="For customers who leave their number with feedback, at most once a month. Google reviews are never rewarded."><OfferFields value={s.feedback_reward} onChange={set("feedback_reward")} testId="feedback-reward" /></Panel>
      <Panel title="WhatsApp opt-in" sub='Customers message your WhatsApp Business number (e.g. "VOUCHER") and get the welcome offer back. Needs the WhatsApp Cloud API connected.'>
        <div className="grid sm:grid-cols-3 gap-3">
          <label className="block"><span className="text-xs muted">WhatsApp number</span><input className="input mt-1" placeholder="+65 6123 4567" value={s.whatsapp.number || ""} onChange={(e) => set("whatsapp")({ ...s.whatsapp, number: e.target.value })} data-testid="wa-number" /></label>
          <label className="block"><span className="text-xs muted">Keyword</span><input className="input mt-1" value={s.whatsapp.keyword} onChange={(e) => set("whatsapp")({ ...s.whatsapp, keyword: e.target.value })} /></label>
          <label className="block"><span className="text-xs muted">Phone number ID (from Meta)</span><input className="input mt-1" value={s.whatsapp.phone_number_id || ""} onChange={(e) => set("whatsapp")({ ...s.whatsapp, phone_number_id: e.target.value })} /></label>
        </div>
      </Panel>
      {err && <p className="text-sm text-[var(--err)]" role="alert" data-testid="capture-settings-error">{err}</p>}
      <button className="btn-gold btn-md" onClick={save} disabled={busy} data-testid="capture-settings-save">{busy ? "Saving…" : "Save settings"}</button>
    </div>
  );
};

// --- Lists ---------------------------------------------------------------------

const useList = (url, params) => {
  const [rows, setRows] = useState(null);
  const key = JSON.stringify(params || {});
  useEffect(() => { api.get(url, { params: JSON.parse(key) }).then((r) => setRows(r.data)).catch(() => setRows([])); }, [url, key]);
  return rows;
};

const tone = { active: "ok", redeemed: "gold", expired: "muted", sent: "ok", logged: "muted", failed: "err" };

const Vouchers = () => {
  const [status, setStatus] = useState("");
  const rows = useList("/vouchers", status ? { status } : {});
  return (
    <Panel title="Vouchers" right={<Seg options={[["", "All"], ["active", "Active"], ["redeemed", "Used"], ["expired", "Expired"]]} value={status} onChange={setStatus} testId="voucher-filter" />}>
      {rows === null ? <Empty text="Loading…" /> : rows.length === 0 ? <Empty text="No vouchers yet. They're issued when customers sign up." /> : (
        <Table testId="voucher-table" cols={["Code", "Offer", "Customer", "Type", "Status", "Expires", "Discount"]}
               rows={rows.map((v) => ({ cells: [v.code, v.title, v.customer, v.kind.replace("_", " "), <Pill tone={tone[v.status]}>{v.status}</Pill>, fmtDate(v.expires_at), v.discount_given != null ? `S$${v.discount_given.toFixed(2)}` : "—"] }))} />
      )}
    </Panel>
  );
};

export const FeedbackList = () => {
  const rows = useList("/feedback");
  return (
    <Panel title="Private feedback" sub="Only you see this. Reply to unhappy customers before they post a public review.">
      {rows === null ? <Empty text="Loading…" /> : rows.length === 0 ? <Empty text="No feedback yet. Print the feedback QR code for tables or receipts." /> : (
        <Table testId="feedback-table" cols={["When", "Rating", "Comment", "Customer"]}
               rows={rows.map((f) => ({ cells: [fmtDateTime(f.created_at), "★".repeat(f.rating), f.comment || "—", f.customer || "Anonymous"] }))} />
      )}
    </Panel>
  );
};

const Messages = () => {
  const rows = useList("/messages");
  return (
    <Panel title="Messages sent" sub='"Logged" means no messaging provider is connected yet, so the message was recorded but not sent.'>
      {rows === null ? <Empty text="Loading…" /> : rows.length === 0 ? <Empty text="No messages yet." /> : (
        <Table testId="message-table" cols={["When", "Channel", "To", "Message", "Status"]}
               rows={rows.map((m) => ({ cells: [fmtDateTime(m.created_at), m.channel, m.customer || m.to, <span className="line-clamp-2 max-w-md block">{m.body}</span>, <Pill tone={tone[m.status]}>{m.status}</Pill>] }))} />
      )}
    </Panel>
  );
};

export default CaptureLive;
