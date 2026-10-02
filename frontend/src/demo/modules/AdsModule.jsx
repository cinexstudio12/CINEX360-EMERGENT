import { useState } from "react";
import { useDemo } from "../DemoContext";
import { Kpi, Modal, Panel, Seg, Table } from "../ui";
import { BarsChart } from "../Charts";
import { adsService, marketingService, fmt } from "@/services";

export default function AdsModule() {
  const d = useDemo();
  const all = adsService.all();
  const [plat, setPlat] = useState("All");
  const rows = plat === "All" ? all : all.filter((a) => a.name === plat);
  const t = rows.reduce((a, x) => ({ spend: a.spend + x.spend, revenue: a.revenue + x.revenue, conv: a.conv + x.conversions, imp: a.imp + x.impressions, clicks: a.clicks + x.clicks }), { spend: 0, revenue: 0, conv: 0, imp: 0, clicks: 0 });
  const [open, setOpen] = useState(false);
  const [step, setStep] = useState(0);
  const [f, setF] = useState({ platform: "Meta Ads", objective: "Get Orders", audience: "inactive", budget: 40 });
  const est = adsService.estimate(f.budget * 30, f.objective);
  const launch = () => { setOpen(false); setStep(0); d.notify("Campaign launched in Demo Mode — advertising APIs not connected"); };

  return (
    <div className="space-y-6" data-testid="ads-module">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Advertising</h1><p className="text-sm muted mt-1">Spend where orders come from.</p></div>
        <div className="flex gap-2 flex-wrap"><Seg options={["All", "Meta Ads", "Google Ads", "TikTok Ads"]} value={plat} onChange={setPlat} testId="ads-platform" /><button className="btn-gold btn-sm" onClick={() => setOpen(true)} data-testid="ads-create-btn">Create Campaign</button></div>
      </div>
      <p className="tag-demo" data-testid="ads-demo-mode">Demo Mode — advertising APIs not connected</p>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Kpi label="Spend (30d)" value={fmt.money(t.spend)} delta={-4.5} testId="ads-kpi-spend" /><Kpi label="Revenue" value={fmt.money(t.revenue)} delta={16.2} testId="ads-kpi-rev" /><Kpi label="ROAS" value={`${(t.revenue / t.spend).toFixed(1)}x`} delta={19.6} testId="ads-kpi-roas" /><Kpi label="Conversions" value={fmt.int(t.conv)} delta={11.4} testId="ads-kpi-conv" />
        <Kpi label="Cost per order" value={fmt.money(t.spend / t.conv, 2)} delta={-9.8} testId="ads-kpi-cpo" /><Kpi label="Impressions" value={fmt.int(t.imp)} delta={6.3} testId="ads-kpi-imp" /><Kpi label="Clicks" value={fmt.int(t.clicks)} delta={8.9} testId="ads-kpi-clicks" /><Kpi label="CTR" value={`${((t.clicks / t.imp) * 100).toFixed(2)}%`} delta={2.4} testId="ads-kpi-ctr" />
      </div>
      <div className="grid lg:grid-cols-[1.4fr_1fr] gap-4">
        <Panel title="Platform performance" sub="Which platform returns the most per dollar?">
          <Table testId="ads-table" cols={["Platform", "Spend", "Revenue", "ROAS", "Conversions", "Cost / order", "CTR"]} rows={all.map((a) => ({ cells: [<span className="text-white font-medium">{a.name}</span>, fmt.money(a.spend), fmt.money(a.revenue), `${a.roas.toFixed(1)}x`, fmt.int(a.conversions), fmt.money(a.cpo, 2), `${a.ctr.toFixed(2)}%`] }))} />
        </Panel>
        <Panel title="Revenue vs spend" sub="Last 30 days"><BarsChart data={all.map((a) => ({ name: a.name.replace(" Ads", ""), revenue: a.revenue }))} xKey="name" yKey="revenue" height={240} /></Panel>
      </div>

      <Modal open={open} onClose={() => { setOpen(false); setStep(0); }} title={`New ad campaign · step ${step + 1} of 3`} wide testId="ad-campaign-modal">
        <div className="text-sm">
          {step === 0 && (
            <div className="space-y-5">
              <div><p className="text-xs muted mb-2">Platform</p><Seg options={["Meta Ads", "Google Ads", "TikTok Ads"]} value={f.platform} onChange={(p) => setF({ ...f, platform: p })} testId="ad-platform" /></div>
              <div><p className="text-xs muted mb-2">Campaign objective</p><div className="grid grid-cols-2 gap-2">{adsService.objectives().map((o) => <button key={o} onClick={() => setF({ ...f, objective: o })} className={`h-12 rounded-xl border text-sm font-medium transition-colors ${f.objective === o ? "border-[var(--gold)] bg-[var(--gold)]/10" : "border-white/10 hover:border-white/25"}`} data-testid={`ad-objective-${o.toLowerCase().replace(/\s/g, "-")}`}>{o}</button>)}</div></div>
            </div>
          )}
          {step === 1 && (
            <div className="space-y-5">
              <label className="block text-xs muted">Audience<select className="input mt-1 appearance-none" value={f.audience} onChange={(e) => setF({ ...f, audience: e.target.value })} data-testid="ad-audience-select">{marketingService.audiences().map((a) => <option key={a.id} value={a.id} className="bg-[#111]">{a.label}</option>)}<option value="lookalike" className="bg-[#111]">Lookalike of VIP customers</option><option value="radius" className="bg-[#111]">People within 3 km of outlets</option></select></label>
              <div><div className="flex justify-between text-xs muted mb-2"><span>Daily budget</span><span className="text-white num font-semibold">{fmt.money(f.budget)} / day</span></div><input type="range" min={10} max={300} step={5} value={f.budget} onChange={(e) => setF({ ...f, budget: Number(e.target.value) })} className="w-full accent-[var(--gold)]" data-testid="ad-budget-slider" /></div>
              <div className="grid grid-cols-3 gap-2">{[["Est. reach", fmt.int(est.reach)], ["Est. orders", fmt.int(est.orders)], ["Est. revenue", fmt.money(est.revenue)]].map(([k, v]) => <div key={k} className="card-2 p-3"><p className="text-[10px] uppercase tracking-wider muted">{k}</p><p className="font-bold num mt-1">{v}</p></div>)}</div>
              <p className="text-[11px] muted">Monthly estimates are simulated from demo benchmarks, not platform forecasts.</p>
            </div>
          )}
          {step === 2 && (
            <div className="grid sm:grid-cols-2 gap-5">
              <div className="card-2 p-4"><p className="text-xs muted mb-3">Creative preview · {f.platform}</p><div className="aspect-[4/5] rounded-lg bg-[var(--bg-3)] overflow-hidden relative"><img src="https://images.unsplash.com/photo-1621996346565-e3dbc646d9a9?auto=format&fit=crop&w=600&q=70" alt="Truffle Pasta" className="h-full w-full object-cover opacity-80" /><div className="absolute inset-x-0 bottom-0 p-4 bg-gradient-to-t from-black/90 to-transparent"><p className="eyebrow">Sora Kitchen</p><p className="font-bold mt-1">{f.objective === "Retarget Customers" ? "We saved your favourite." : "Truffle Pasta. This week only."}</p><p className="text-xs text-[var(--text-2)] mt-1">{f.objective === "Awareness" ? "Three outlets. One kitchen you'll remember." : "Order direct and skip the queue."}</p></div></div></div>
              <div className="space-y-3"><p className="font-semibold">Summary</p>{[["Platform", f.platform], ["Objective", f.objective], ["Audience", marketingService.audiences().find((a) => a.id === f.audience)?.label || f.audience], ["Budget", `${fmt.money(f.budget)} / day`], ["Est. monthly revenue", fmt.money(est.revenue)]].map(([k, v]) => <div key={k} className="flex justify-between border-b border-white/[0.06] pb-2"><span className="muted">{k}</span><span className="num text-right">{v}</span></div>)}<p className="tag-demo mt-2">Demo Mode — advertising APIs not connected</p></div>
            </div>
          )}
          <div className="mt-6 flex justify-between">
            <button className="btn-ghost btn-sm" onClick={() => (step === 0 ? setOpen(false) : setStep(step - 1))} data-testid="ad-back-btn">{step === 0 ? "Cancel" : "Back"}</button>
            {step < 2 ? <button className="btn-gold btn-sm" onClick={() => setStep(step + 1)} data-testid="ad-next-btn">Continue</button> : <button className="btn-gold btn-sm" onClick={launch} data-testid="ad-launch-btn">Launch campaign (simulated)</button>}
          </div>
        </div>
      </Modal>
    </div>
  );
}
