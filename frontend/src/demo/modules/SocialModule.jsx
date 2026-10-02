import { useState } from "react";
import { Sparkles } from "lucide-react";
import { useDemo } from "../DemoContext";
import { Kpi, Modal, Panel, Pill, Seg, DemoTag, Insight, statusTone } from "../ui";
import { socialService, fmt } from "@/services";

export default function SocialModule() {
  const d = useDemo();
  const [plat, setPlat] = useState("All");
  const [posts, setPosts] = useState(socialService.posts());
  const [open, setOpen] = useState(false);
  const [preview, setPreview] = useState(null);
  const [f, setF] = useState({ platform: "Instagram", title: "", caption: "", idea: "", day: 12 });
  const P = socialService.platforms();
  const tot = plat === "All" ? P.reduce((a, p) => ({ followers: a.followers + p.followers, reach: a.reach + p.reach, engagement: a.engagement + p.engagement / 3, clicks: a.clicks + p.clicks, visits: a.visits + p.visits }), { followers: 0, reach: 0, engagement: 0, clicks: 0, visits: 0 }) : P.find((p) => p.name === plat);
  const schedule = () => { setPosts((p) => [...p, { id: `p${p.length + 1}`, day: f.day, platform: f.platform, title: f.title || "Untitled post", status: "Scheduled" }]); setOpen(false); d.notify("Post scheduled (simulation)"); setF({ platform: "Instagram", title: "", caption: "", idea: "", day: 12 }); };

  return (
    <div className="space-y-6" data-testid="social-module">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Social Media</h1><p className="text-sm muted mt-1">One calendar. Every platform.</p></div>
        <div className="flex gap-2 flex-wrap"><Seg options={["All", "Instagram", "Facebook", "TikTok"]} value={plat} onChange={setPlat} testId="social-platform" /><button className="btn-gold btn-sm" onClick={() => setOpen(true)} data-testid="social-create-btn">Create Post</button></div>
      </div>
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        <Kpi label="Followers" value={fmt.int(tot.followers)} delta={3.4} testId="soc-kpi-followers" /><Kpi label="Reach" value={fmt.int(tot.reach)} delta={12.8} testId="soc-kpi-reach" /><Kpi label="Engagement" value={`${tot.engagement.toFixed(1)}%`} delta={1.9} testId="soc-kpi-eng" /><Kpi label="Clicks" value={fmt.int(tot.clicks)} delta={7.2} testId="soc-kpi-clicks" /><Kpi label="Profile visits" value={fmt.int(tot.visits)} delta={5.5} testId="soc-kpi-visits" />
      </div>
      <Insight text={socialService.recommendation()} action="Create a reel" onAction={() => { setF({ ...f, platform: "Instagram", title: "Behind the scenes — kitchen reel" }); setOpen(true); }} testId="social-insight" />
      <Panel title="Content calendar" sub="June · click a post to preview" right={<DemoTag />}>
        <div className="grid grid-cols-7 gap-1.5 text-xs">
          {["M", "T", "W", "T", "F", "S", "S"].map((w, i) => <p key={i} className="text-center muted py-1">{w}</p>)}
          {Array.from({ length: 30 }, (_, i) => i + 1).map((day) => {
            const ps = posts.filter((p) => p.day === day && (plat === "All" || p.platform === plat));
            return (
              <div key={day} className={`min-h-[64px] rounded-lg border p-1.5 ${ps.length ? "border-white/15 bg-white/[0.02]" : "border-white/[0.05]"}`}>
                <p className="muted num">{day}</p>
                {ps.map((p) => <button key={p.id} onClick={() => setPreview(p)} className="mt-1 w-full text-left truncate rounded px-1.5 py-1 text-[10px] bg-[var(--gold)]/15 text-[var(--gold-2)] hover:bg-[var(--gold)]/25" data-testid={`post-${p.id}`}>{p.platform[0]} · {p.title}</button>)}
              </div>
            );
          })}
        </div>
      </Panel>
      <Modal open={open} onClose={() => setOpen(false)} title="Create post" wide testId="post-modal">
        <div className="grid sm:grid-cols-2 gap-5 text-sm">
          <div className="space-y-3">
            <Seg options={["Instagram", "Facebook", "TikTok"]} value={f.platform} onChange={(p) => setF({ ...f, platform: p })} testId="post-platform" />
            <input className="input" placeholder="Post topic (e.g. Truffle Pasta launch)" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} data-testid="post-title-input" />
            <label className="block text-xs muted">Schedule day<input type="number" min={1} max={30} className="input mt-1 num" value={f.day} onChange={(e) => setF({ ...f, day: Number(e.target.value) })} data-testid="post-day-input" /></label>
            <div className="flex gap-2 flex-wrap"><button className="btn-ghost btn-sm" onClick={() => setF({ ...f, caption: socialService.caption(f.title || "New on the menu") })} data-testid="post-gen-caption-btn"><Sparkles size={12} /> Generate Caption</button><button className="btn-ghost btn-sm" onClick={() => setF({ ...f, idea: socialService.imageIdea(f.title || "Truffle Pasta") })} data-testid="post-gen-image-btn"><Sparkles size={12} /> Generate Image Idea</button></div>
            {f.idea && <div className="card-2 p-3 text-xs text-[var(--text-2)] leading-relaxed" data-testid="post-image-idea"><p className="text-[10px] uppercase tracking-wider text-[var(--gold)] mb-1">Image idea</p>{f.idea}</div>}
          </div>
          <div className="flex flex-col">
            <p className="text-xs muted mb-1">Preview</p>
            <div className="card-2 p-4 flex-1"><div className="flex items-center gap-2 mb-3"><span className="h-7 w-7 rounded-full bg-[var(--gold)]" /><p className="text-xs font-semibold">sorakitchen.sg <span className="muted font-normal">· {f.platform}</span></p></div><div className="aspect-square rounded-lg bg-[var(--bg-3)] grid place-items-center text-xs muted mb-3">Image</div><p className="text-xs whitespace-pre-wrap leading-relaxed" data-testid="post-caption-preview">{f.caption || "Your caption will appear here."}</p></div>
            <div className="flex gap-2 mt-3"><button className="btn-ghost btn-md flex-1" onClick={() => d.notify("Preview opened (simulation)")}>Preview</button><button className="btn-gold btn-md flex-1" onClick={schedule} data-testid="post-schedule-btn">Schedule</button></div>
          </div>
        </div>
      </Modal>
      <Modal open={!!preview} onClose={() => setPreview(null)} title={preview?.title} testId="post-preview-modal">
        {preview && <div className="text-sm space-y-3"><div className="flex gap-2"><Pill tone="gold">{preview.platform}</Pill><Pill tone={statusTone(preview.status)}>{preview.status}</Pill></div><p className="text-xs text-[var(--text-2)] whitespace-pre-wrap leading-relaxed">{socialService.caption(preview.title)}</p><p className="text-xs muted">Scheduled for June {preview.day}</p></div>}
      </Modal>
    </div>
  );
}
