import { useCallback, useEffect, useState } from "react";
import { Check, Copy, Plus, RefreshCw, Star } from "lucide-react";
import { useDemo } from "../DemoContext";
import { Empty, Kpi, Panel, Pill, Seg } from "../ui";
import { FeedbackList } from "./CaptureLive";
import { api, apiError } from "@/lib/api";
import { fmtDate } from "@/lib/time";

// Reviews: public reviews with AI-drafted replies you approve, and private feedback from the feedback QR.

export const SECTIONS = [["public", "Google reviews"], ["private", "Private feedback"]];
export const Stars = ({ n }) => <span className="inline-flex" aria-label={`${n} stars`}>{[1, 2, 3, 4, 5].map((i) => <Star key={i} size={13} className={i <= n ? "fill-[var(--gold)] text-[var(--gold)]" : "text-white/20"} />)}</span>;

const ReviewsLive = () => {
  const d = useDemo();
  const [section, setSection] = useState(SECTIONS.some(([s]) => s === d.tab) ? d.tab : "public");
  return (
    <div className="space-y-6" data-testid="reviews-live">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Reviews</h1><p className="text-sm muted mt-1">Reply to every review, kindly and quickly.</p></div>
        <Seg options={SECTIONS} value={section} onChange={setSection} testId="reviews-section" />
      </div>
      {section === "public" ? <Public /> : <FeedbackList />}
    </div>
  );
};

const Public = () => {
  const d = useDemo();
  const [data, setData] = useState(null);
  const [adding, setAdding] = useState(false);
  const load = useCallback(() => { api.get("/reviews").then((r) => setData(r.data)).catch(() => setData(false)); }, []);
  useEffect(load, [load]);
  if (data === null) return <Empty text="Loading…" />;
  if (data === false) return <Empty text="Couldn't load reviews." />;
  return (
    <>
      {!data.google_connected && <p className="text-xs muted" data-testid="google-note">Google isn't connected yet (waiting for Google's approval). Paste reviews in to get a reply drafted, then post the reply on Google yourself.</p>}
      <div className="grid grid-cols-3 gap-3">
        <Kpi label="Reviews" value={data.summary.count} />
        <Kpi label="Average" value={data.summary.average != null ? `${data.summary.average} ★` : "—"} />
        <Kpi label="Replied" value={data.summary.replied} />
      </div>
      <button className="btn-gold btn-md" onClick={() => setAdding((a) => !a)} data-testid="review-add"><Plus size={15} /> Add a review</button>
      {adding && <AddReview onSaved={() => { setAdding(false); load(); d.notify("Reply drafted"); }} />}
      <Panel title="Reviews">
        {data.items.length === 0 ? <Empty text="No reviews yet." /> : (
          <div className="space-y-3">{data.items.map((r) => <ReviewCard key={r.id} r={r} onChange={load} />)}</div>
        )}
      </Panel>
    </>
  );
};

const AddReview = ({ onSaved }) => {
  const [f, setF] = useState({ author: "", rating: 5, text: "" });
  const [err, setErr] = useState("");
  const save = async (e) => {
    e.preventDefault(); setErr("");
    try { await api.post("/reviews", { author: f.author || null, rating: Number(f.rating), text: f.text || null }); onSaved(); } catch (ex) { setErr(apiError(ex)); }
  };
  return (
    <Panel title="Paste a review">
      <form onSubmit={save} className="grid sm:grid-cols-4 gap-3 text-sm" data-testid="review-form">
        <label className="block sm:col-span-2"><span className="text-xs muted">Reviewer's name</span><input className="input mt-1" value={f.author} onChange={(e) => setF({ ...f, author: e.target.value })} data-testid="review-author" /></label>
        <label className="block"><span className="text-xs muted">Stars</span>
          <select className="input mt-1" value={f.rating} onChange={(e) => setF({ ...f, rating: e.target.value })} data-testid="review-rating">{[5, 4, 3, 2, 1].map((n) => <option key={n} value={n}>{n}</option>)}</select></label>
        <label className="block sm:col-span-4"><span className="text-xs muted">What they wrote</span><textarea className="input mt-1 h-24 py-2" value={f.text} onChange={(e) => setF({ ...f, text: e.target.value })} data-testid="review-text" /></label>
        {err && <p className="sm:col-span-4 text-[var(--err)]">{err}</p>}
        <button className="btn-gold btn-md justify-self-start" data-testid="review-save">Save and draft a reply</button>
      </form>
    </Panel>
  );
};

const ReviewCard = ({ r, onChange }) => {
  const d = useDemo();
  const [text, setText] = useState(r.reply_text || "");
  const [err, setErr] = useState("");
  useEffect(() => setText(r.reply_text || ""), [r.reply_text]);
  const call = async (fn, ok) => { setErr(""); try { await fn(); if (ok) d.notify(ok); onChange(); } catch (ex) { setErr(apiError(ex)); } };
  const dirty = text !== (r.reply_text || "");
  return (
    <div className="card-2 p-4 space-y-3" data-testid="review-card">
      <div className="flex items-center gap-3 flex-wrap text-sm">
        <Stars n={r.rating} /><span className="font-semibold">{r.author || "A customer"}</span><span className="text-xs muted">{fmtDate(r.reviewed_at)}</span>
        <Pill tone={{ posted: "ok", approved: "gold", draft: "muted", none: "warn" }[r.reply_status]}>{r.reply_status === "none" ? "no reply" : r.reply_status}</Pill>
        {r.reply_source === "template" && <Pill>template</Pill>}
      </div>
      {r.text && <p className="text-sm text-[var(--text-2)]">“{r.text}”</p>}
      {r.reply_status === "posted" ? <p className="text-sm border-l-2 border-[var(--gold)] pl-3">{r.reply_text}</p> : (
        <textarea className="input h-24 py-2 text-sm" value={text} onChange={(e) => setText(e.target.value)} placeholder="Your reply" data-testid="review-reply" />
      )}
      {err && <p className="text-sm text-[var(--err)]" role="alert">{err}</p>}
      <div className="flex gap-2 flex-wrap">
        {["none", "draft"].includes(r.reply_status) && <>
          <button className="btn-gold btn-sm" disabled={!text.trim()} data-testid="review-approve"
                  onClick={() => call(async () => { if (dirty) await api.put(`/reviews/${r.id}/reply`, { text }); await api.post(`/reviews/${r.id}/approve`); }, "Reply approved")}><Check size={13} /> Approve reply</button>
          <button className="btn-ghost btn-sm" onClick={() => call(() => api.post(`/reviews/${r.id}/draft`), "New draft written")} data-testid="review-redraft"><RefreshCw size={13} /> New draft</button>
        </>}
        {r.reply_status === "approved" && <>
          <button className="btn-ghost btn-sm" onClick={() => navigator.clipboard?.writeText(r.reply_text).then(() => d.notify("Reply copied"), () => {})}><Copy size={13} /> Copy reply</button>
          <button className="btn-gold btn-sm" onClick={() => call(() => api.post(`/reviews/${r.id}/mark-posted`), "Marked as posted")} data-testid="review-mark-posted">I've posted it on Google</button>
        </>}
      </div>
    </div>
  );
};

export default ReviewsLive;
