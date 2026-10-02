import { useState } from "react";
import { useDemo } from "../DemoContext";
import { Panel, Pill, DemoTag, Insight, Table } from "../ui";
import { competitorService } from "@/services";

export default function CompetitorsModule() {
  const d = useDemo();
  const list = competitorService.list();
  const [sel, setSel] = useState(list[1]);
  return (
    <div className="space-y-6" data-testid="competitors-module">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Competitor Intelligence</h1><p className="text-sm muted mt-1">Publicly visible signals around your Orchard outlet.</p></div>
        <DemoTag>Simulated · public data only</DemoTag>
      </div>
      <Insight text={competitorService.opportunity()} action="Launch lunch offer" onAction={() => d.go("marketing")} testId="competitor-insight" />
      <div className="grid lg:grid-cols-[1.2fr_1fr] gap-4">
        <Panel title="Nearby" sub="Click a marker">
          <div className="relative aspect-[4/3] rounded-xl overflow-hidden border border-white/[0.08] bg-[var(--bg-2)]" data-testid="competitor-map">
            <div className="absolute inset-0 opacity-30" style={{ backgroundImage: "linear-gradient(rgba(255,255,255,0.08) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.08) 1px, transparent 1px)", backgroundSize: "40px 40px" }} />
            <div className="absolute left-[10%] right-[20%] top-[55%] h-3 bg-white/[0.05] -rotate-6 rounded-full" /><div className="absolute left-[45%] top-[5%] bottom-[10%] w-3 bg-white/[0.05] rotate-12 rounded-full" />
            {[250, 500, 800].map((r, i) => <div key={r} className="absolute rounded-full border border-[var(--gold)]/20" style={{ left: "50%", top: "52%", width: `${(i + 1) * 30}%`, height: `${(i + 1) * 30}%`, transform: "translate(-50%,-50%)" }} />)}
            {list.map((c) => (
              <button key={c.name} onClick={() => setSel(c)} className="absolute -translate-x-1/2 -translate-y-1/2 flex flex-col items-center group" style={{ left: `${c.x}%`, top: `${c.y}%` }} data-testid={`competitor-pin-${c.name.replace(/\s/g, "-").toLowerCase()}`}>
                <span className={`h-4 w-4 rounded-full ring-4 transition-transform group-hover:scale-125 ${c.you ? "bg-[var(--gold)] ring-[var(--gold)]/25" : sel?.name === c.name ? "bg-white ring-white/25" : "bg-[var(--text-3)] ring-white/10"}`} />
                <span className={`mt-1 text-[10px] whitespace-nowrap px-1.5 py-0.5 rounded bg-black/70 ${c.you ? "text-[var(--gold-2)]" : "text-[var(--text-2)]"}`}>{c.name}{c.dist ? ` · ${c.dist}` : ""}</span>
              </button>
            ))}
          </div>
        </Panel>
        <Panel title={sel.name} sub={sel.dist ? `${sel.dist} away` : "Your Orchard outlet"} right={sel.you && <Pill tone="gold">You</Pill>}>
          <div className="grid grid-cols-2 gap-2 text-sm">{[["Rating", `${sel.rating} ★`], ["Reviews", sel.reviews.toLocaleString()], ["Price", sel.price], ["Cuisine", sel.cuisine], ["Popular periods", sel.peak], ["Promotion", sel.promo]].map(([k, v]) => <div key={k} className="card-2 p-3"><p className="text-[10px] uppercase tracking-wider muted">{k}</p><p className="font-semibold mt-1 text-sm">{v}</p></div>)}</div>
          <p className="mt-4 text-xs muted leading-relaxed">Based on publicly visible listings and menus. Cinex360 does not access private competitor data.</p>
        </Panel>
      </div>
      <Panel title="Comparison" sub="Visible menu positioning and activity">
        <Table testId="competitor-table" cols={["Business", "Distance", "Rating", "Reviews", "Price", "Cuisine", "Promotional activity"]} onRow={setSel} rows={list.map((c) => ({ raw: c, cells: [<span className={c.you ? "text-[var(--gold-2)] font-medium" : "text-white font-medium"}>{c.name}</span>, c.dist || "—", `${c.rating} ★`, c.reviews.toLocaleString(), c.price, c.cuisine, c.promo] }))} />
      </Panel>
    </div>
  );
}
