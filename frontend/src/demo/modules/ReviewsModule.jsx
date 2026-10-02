import { useState } from "react";
import { Sparkles, Star } from "lucide-react";
import { useDemo } from "../DemoContext";
import { Kpi, Panel, Pill, Seg, DemoTag, Empty, statusTone } from "../ui";
import { reviewsService } from "@/services";

export default function ReviewsModule() {
  const d = useDemo();
  const [filter, setFilter] = useState("All");
  const [reviews, setReviews] = useState(reviewsService.list());
  const [drafts, setDrafts] = useState({});
  const list = reviews.filter((r) => filter === "All" || (filter === "Unanswered" ? !r.answered : r.sentiment === filter));
  const avg = (reviews.reduce((s, r) => s + r.rating, 0) / reviews.length).toFixed(1);
  const answered = Math.round((reviews.filter((r) => r.answered).length / reviews.length) * 100);
  const gen = (r) => setDrafts((x) => ({ ...x, [r.id]: "…" })) || setTimeout(() => setDrafts((x) => ({ ...x, [r.id]: reviewsService.reply(r) })), 700);
  const send = (r) => { setReviews((rs) => rs.map((x) => (x.id === r.id ? { ...x, answered: true } : x))); setDrafts((x) => ({ ...x, [r.id]: undefined })); d.notify("Reply posted (simulation)"); };

  return (
    <div className="space-y-6" data-testid="reviews-module">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Reviews</h1><p className="text-sm muted mt-1">Google, Facebook, Tripadvisor and delivery platforms in one inbox.</p></div>
        <DemoTag>Simulated reviews</DemoTag>
      </div>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Kpi label="Average Rating" value={`${avg} ★`} delta={1.2} testId="rev-kpi-avg" /><Kpi label="New Reviews (7d)" value={reviews.length} delta={9} testId="rev-kpi-new" /><Kpi label="Response Rate" value={`${answered}%`} delta={answered - 68} testId="rev-kpi-rate" /><Kpi label="Sentiment" value={`${Math.round((reviews.filter((r) => r.sentiment === "Positive").length / reviews.length) * 100)}% positive`} delta={2.6} testId="rev-kpi-sent" />
      </div>
      <Seg options={["All", "Positive", "Neutral", "Negative", "Unanswered"]} value={filter} onChange={setFilter} testId="reviews-filter" />
      {list.length === 0 ? <Empty text="Nothing here." /> : (
        <div className="grid lg:grid-cols-2 gap-3">
          {list.map((r) => (
            <Panel key={r.id} testId={`review-${r.id}`}>
              <div className="flex items-start justify-between gap-3"><div><p className="font-semibold text-sm">{r.author} <span className="muted font-normal">· {r.source}</span></p><div className="flex items-center gap-0.5 mt-1 text-[var(--gold)]">{Array.from({ length: 5 }, (_, i) => <Star key={i} size={12} fill={i < r.rating ? "currentColor" : "none"} className={i < r.rating ? "" : "text-white/15"} />)}</div></div><div className="flex gap-1.5"><Pill tone={statusTone(r.sentiment)}>{r.sentiment}</Pill>{r.answered && <Pill tone="muted">Answered</Pill>}</div></div>
              <p className="mt-3 text-sm text-[var(--text-2)] leading-relaxed">{r.text}</p>
              <p className="mt-2 text-[11px] muted">{r.when}</p>
              {!r.answered && (drafts[r.id] ? (
                <div className="mt-4"><textarea className="input min-h-[96px] py-3 text-xs leading-relaxed resize-none" value={drafts[r.id]} onChange={(e) => setDrafts({ ...drafts, [r.id]: e.target.value })} data-testid={`review-draft-${r.id}`} /><div className="flex gap-2 mt-2"><button className="btn-gold btn-sm" onClick={() => send(r)} data-testid={`review-send-${r.id}`}>Post reply</button><button className="btn-ghost btn-sm" onClick={() => gen(r)}>Regenerate</button></div></div>
              ) : <button className="btn-ghost btn-sm mt-4" onClick={() => gen(r)} data-testid={`review-gen-${r.id}`}><Sparkles size={12} /> Generate AI Reply</button>)}
            </Panel>
          ))}
        </div>
      )}
    </div>
  );
}
