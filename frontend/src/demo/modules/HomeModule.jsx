import { useDemo } from "../DemoContext";
import { Kpi, Panel, Insight, DemoTag } from "../ui";
import { TrendChart, BarsChart, Donut, Legend } from "../Charts";
import { analyticsService, fmt } from "@/services";

export default function HomeModule() {
  const d = useDemo();
  const k = analyticsService.kpis(d.outlet, d.range);
  const ch = analyticsService.channels(d.outlet, d.range);
  const nvr = analyticsService.newVsReturning(d.outlet, d.range);
  const actions = analyticsService.actions().slice(0, 3);
  const donut = nvr.map((x, i) => ({ ...x, color: i === 0 ? "#D4AF37" : "#2e2e2e", label: fmt.int(x.value) }));

  return (
    <div className="space-y-6" data-testid="home-module">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight" data-testid="home-greeting">{d.greeting}</h1><p className="text-sm muted mt-1">Here's how {d.business} is doing.</p></div>
        <DemoTag />
      </div>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Kpi label="Revenue" value={fmt.money(k.revenue)} delta={k.changes.revenue} testId="kpi-revenue" />
        <Kpi label="Orders" value={fmt.int(k.orders)} delta={k.changes.orders} testId="kpi-orders" />
        <Kpi label="Average Order" value={fmt.money(k.aov, 2)} delta={k.changes.aov} testId="kpi-aov" />
        <Kpi label="Returning Customers" value={`${k.returningPct}%`} delta={k.changes.returningPct} testId="kpi-returning" />
        <Kpi label="Marketing Revenue" value={fmt.money(k.marketingRevenue)} delta={k.changes.marketingRevenue} testId="kpi-mkt-rev" />
        <Kpi label="Ad Spend" value={fmt.money(k.adSpend)} delta={k.changes.adSpend} testId="kpi-ad-spend" />
        <Kpi label="ROAS" value={`${k.roas.toFixed(1)}x`} delta={k.changes.roas} testId="kpi-roas" />
        <Kpi label="Estimated Profit" value={fmt.money(k.profit)} delta={k.changes.profit} testId="kpi-profit" />
      </div>
      <div className="space-y-3">{analyticsService.insights().slice(0, 1).map((i) => <Insight key={i.text} text={i.text} action={i.action} onAction={() => d.go(i.target)} testId="home-insight" />)}</div>
      <div className="grid lg:grid-cols-2 gap-4">
        <Panel title="Revenue trend" sub="Last 7 days"><TrendChart data={analyticsService.trend()} /></Panel>
        <Panel title="Orders by channel" sub="Where are orders coming from?"><BarsChart data={ch} xKey="name" yKey="orders" colorKey="color" formatter={(v) => `${v} orders`} /></Panel>
        <Panel title="Revenue by channel" sub="Which channel makes the most money?">
          <div className="grid grid-cols-[1fr_1.2fr] gap-4 items-center"><Donut data={ch.map((c) => ({ name: c.name, value: c.revenue, color: c.color }))} height={180} /><Legend data={ch.map((c) => ({ name: c.name, color: c.color, label: fmt.money(c.revenue) }))} /></div>
        </Panel>
        <Panel title="New vs returning" sub="How many customers come back?">
          <div className="grid grid-cols-[1fr_1.2fr] gap-4 items-center"><Donut data={donut} height={180} /><div><p className="text-3xl font-extrabold num">{k.returningPct}%</p><p className="text-xs muted mt-1">returning</p><Legend data={donut} /></div></div>
        </Panel>
      </div>
      <Panel title="What should I do today?" sub="Data → Action" right={<button className="text-xs text-[var(--gold)]" onClick={() => d.go("ai")}>Ask Cinex AI →</button>} testId="home-actions">
        <div className="grid md:grid-cols-3 gap-3">
          {actions.map((a, i) => (
            <div key={a.id} className="card-2 p-4 flex flex-col"><p className="text-xs text-[var(--gold)] num font-bold">0{i + 1}</p><p className="mt-2 font-semibold text-sm">{a.title}</p><p className="mt-1 text-xs text-[var(--text-3)] flex-1">{a.body}</p><p className="mt-3 text-xs muted">{a.metric}: <span className="text-white num">{a.value}</span></p><button onClick={() => d.go(a.target)} className="btn-ghost btn-sm mt-3 self-start" data-testid={`home-action-${a.id}`}>{a.cta}</button></div>
          ))}
        </div>
      </Panel>
    </div>
  );
}
