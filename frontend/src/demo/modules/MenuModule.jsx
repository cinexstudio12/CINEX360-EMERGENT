import { useState } from "react";
import { useDemo } from "../DemoContext";
import { Kpi, Modal, Panel, Pill, Seg, DemoTag, Insight, Table } from "../ui";
import { menuService, fmt } from "@/services";

const CLS = ["All", "Stars", "Workhorses", "Puzzles", "Low Performers"];
const TONE = { Stars: "gold", Workhorses: "ok", Puzzles: "warn", "Low Performers": "err" };

export default function MenuModule() {
  const d = useDemo();
  const [cls, setCls] = useState("All");
  const [opp, setOpp] = useState(null);
  const m = menuService.matrix();
  const list = m.filter((x) => cls === "All" || x.cls === cls);
  const totalRev = m.reduce((s, x) => s + x.revenue, 0);
  const avgMargin = m.reduce((s, x) => s + x.margin, 0) / m.length;

  return (
    <div className="space-y-6" data-testid="menu-module">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Menu Intelligence</h1><p className="text-sm muted mt-1">Which items drive profit?</p></div>
        <DemoTag />
      </div>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3"><Kpi label="Menu revenue (30d)" value={fmt.money(totalRev)} delta={7.8} testId="menu-kpi-rev" /><Kpi label="Average margin" value={fmt.pct(avgMargin * 100, 0)} delta={1.4} testId="menu-kpi-margin" /><Kpi label="Stars" value={m.filter((x) => x.cls === "Stars").length} testId="menu-kpi-stars" /><Kpi label="Low performers" value={m.filter((x) => x.cls === "Low Performers").length} testId="menu-kpi-low" /></div>
      <div className="space-y-3">{menuService.recommendations().map((r, i) => <Insight key={i} text={r} action={i === 0 ? "View Growth Opportunity" : undefined} onAction={() => setOpp(m.find((x) => x.name === "Truffle Pasta"))} testId={`menu-insight-${i}`} />)}</div>
      <div className="grid lg:grid-cols-[1fr_1.6fr] gap-4">
        <Panel title="Menu matrix" sub="Popularity × margin">
          <div className="relative aspect-square rounded-xl border border-white/[0.08] bg-[var(--bg-2)]">
            <div className="absolute inset-0 grid grid-cols-2 grid-rows-2 text-[10px] uppercase tracking-wider muted"><p className="p-2 border-r border-b border-white/[0.06]">Puzzles</p><p className="p-2 border-b border-white/[0.06] text-right text-[var(--gold)]">Stars</p><p className="p-2 border-r border-white/[0.06] self-end">Low</p><p className="p-2 text-right self-end">Workhorses</p></div>
            {m.map((x) => <button key={x.id} title={x.name} onClick={() => setOpp(x)} className={`absolute h-3 w-3 -translate-x-1/2 translate-y-1/2 rounded-full ring-2 ring-[var(--bg-2)] transition-transform hover:scale-150 ${x.cls === "Stars" ? "bg-[var(--gold)]" : x.cls === "Workhorses" ? "bg-[var(--ok)]" : x.cls === "Puzzles" ? "bg-[var(--warn)]" : "bg-[var(--err)]"}`} style={{ left: `${8 + x.popularity * 0.84}%`, bottom: `${8 + ((x.margin - 0.5) / 0.35) * 84}%` }} data-testid={`matrix-dot-${x.id}`} />)}
          </div>
          <p className="text-[10px] muted mt-2 flex justify-between"><span>← Lower popularity</span><span>Higher popularity →</span></p>
        </Panel>
        <Panel title="Items" sub="Click an item for its growth opportunity" right={<Seg options={CLS} value={cls} onChange={setCls} testId="menu-class" />}>
          <Table testId="menu-table" onRow={setOpp} cols={["Item", "Class", "Qty (30d)", "Revenue", "Food cost", "Margin", "Popularity"]} rows={list.map((x) => ({ raw: x, cells: [<span className="text-white font-medium">{x.name}</span>, <Pill tone={TONE[x.cls]}>{x.cls}</Pill>, x.qty30, fmt.money(x.revenue), fmt.money(x.cost, 2), fmt.pct(x.margin * 100, 0), `${x.popularity}%`] }))} />
        </Panel>
      </div>
      <Modal open={!!opp} onClose={() => setOpp(null)} title={opp ? `${opp.name} · growth opportunity` : ""} testId="menu-opportunity-modal">
        {opp && (
          <div className="text-sm space-y-4">
            <div className="flex gap-2"><Pill tone={TONE[opp.cls]}>{opp.cls}</Pill><Pill tone="muted">{opp.rating} ★</Pill></div>
            <div className="grid grid-cols-3 gap-2">{[["Margin", fmt.pct(opp.margin * 100, 0)], ["Revenue", fmt.money(opp.revenue)], ["Sold", opp.qty30]].map(([k, v]) => <div key={k} className="card-2 p-3"><p className="text-[10px] uppercase tracking-wider muted">{k}</p><p className="font-bold num mt-1">{v}</p></div>)}</div>
            <p className="text-[var(--text-2)] leading-relaxed">{opp.cls === "Puzzles" ? `${opp.name} earns ${fmt.pct(opp.margin * 100, 0)} margin but sells below average. Moving it to the top of the menu and featuring it on social could lift volume ~25%, worth an estimated ${fmt.money(opp.revenue * 0.25)}/month.` : opp.cls === "Stars" ? `${opp.name} is a Star — protect it. Keep it visible, avoid discounting and use it as the anchor in campaigns.` : opp.cls === "Workhorses" ? `${opp.name} is popular but margin is below average. A S$1 price increase or portion-cost review would add roughly ${fmt.money(opp.qty30 * 1)}/month.` : `${opp.name} is low on both popularity and margin. Consider re-engineering the recipe, bundling it, or removing it to simplify the menu.`}</p>
            <p className="text-[11px] muted">Estimated opportunity · simulated</p>
            <div className="flex gap-2"><button className="btn-gold btn-sm" onClick={() => d.go("marketing")} data-testid="menu-create-promo-btn">Create Promotion</button><button className="btn-ghost btn-sm" onClick={() => d.go("social")}>Feature on social</button></div>
          </div>
        )}
      </Modal>
    </div>
  );
}
