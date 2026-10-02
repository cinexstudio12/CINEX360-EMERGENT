import { useState } from "react";
import { useDemo } from "../DemoContext";
import { Kpi, Panel, Seg, DemoTag, Table } from "../ui";
import { TrendChart, BarsChart, Donut, Legend } from "../Charts";
import { analyticsService, adsService, deliveryService, marketingService, menuService, fmt } from "@/services";
import { DATE_RANGES } from "@/data/demo";

const TABS = [["revenue", "Revenue"], ["orders", "Orders"], ["customers", "Customers"], ["marketing", "Marketing"], ["menu", "Menu"], ["delivery", "Delivery"], ["operations", "Operations"], ["outlets", "Outlets"]];

export default function AnalyticsModule() {
  const d = useDemo();
  const tab = d.tab && d.tab !== "__more" ? d.tab : "revenue";
  const [custom, setCustom] = useState(false);
  const k = analyticsService.kpis(d.outlet, d.range);
  const ch = analyticsService.channels(d.outlet, d.range);

  const Q = ({ q, children, span }) => <Panel title={q} className={span ? "lg:col-span-2" : ""}>{children}</Panel>;

  return (
    <div className="space-y-6" data-testid="analytics-module">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Analytics</h1><p className="text-sm muted mt-1">Every chart answers a business question.</p></div>
        <div className="flex items-center gap-2 flex-wrap"><Seg options={[...DATE_RANGES.map((r) => [r.id, r.label]), ["custom", "Custom"]]} value={custom ? "custom" : d.range} onChange={(v) => { if (v === "custom") { setCustom(true); d.notify("Custom range: using last 30 days in demo"); d.setRange("30d"); } else { setCustom(false); d.setRange(v); } }} testId="analytics-range" /><DemoTag /></div>
      </div>
      <Seg options={TABS} value={tab} onChange={d.setTab} testId="analytics-tab" />

      {tab === "revenue" && <div className="grid lg:grid-cols-2 gap-4">
        <div className="grid grid-cols-2 gap-3 lg:col-span-2 sm:grid-cols-4"><Kpi label="Revenue" value={fmt.money(k.revenue)} delta={k.changes.revenue} testId="an-kpi-rev" /><Kpi label="Orders" value={fmt.int(k.orders)} delta={k.changes.orders} /><Kpi label="Average order" value={fmt.money(k.aov, 2)} delta={k.changes.aov} /><Kpi label="Est. profit" value={fmt.money(k.profit)} delta={k.changes.profit} /></div>
        <Q q="How is revenue trending?"><TrendChart data={analyticsService.trend()} /></Q>
        <Q q="Which channel makes the most money?"><div className="grid grid-cols-[1fr_1.2fr] gap-4 items-center"><Donut data={ch.map((c) => ({ name: c.name, value: c.revenue, color: c.color }))} height={200} /><Legend data={ch.map((c) => ({ name: c.name, color: c.color, label: fmt.money(c.revenue) }))} /></div></Q>
        <Q q="Which channel is most profitable?" span><Table testId="channel-profit-table" cols={["Channel", "Revenue", "Orders", "Margin", "Est. profit"]} rows={[...ch].sort((a, b) => b.profit - a.profit).map((c) => ({ cells: [<span className="text-white font-medium">{c.name}</span>, fmt.money(c.revenue), fmt.int(c.orders), fmt.pct(c.margin * 100, 0), fmt.money(c.profit)] }))} /></Q>
      </div>}

      {tab === "orders" && <div className="grid lg:grid-cols-2 gap-4">
        <Q q="What time generates most sales?" span><BarsChart data={analyticsService.hourly()} xKey="hour" yKey="orders" height={240} formatter={(v) => `${v} orders`} /><p className="mt-3 text-xs text-[var(--text-2)]">Lunch (12–2 PM) drives 31% of daily orders; 2–5 PM is the weakest window at 17%.</p></Q>
        <Q q="Where are orders coming from?"><BarsChart data={ch} xKey="name" yKey="orders" colorKey="color" formatter={(v) => `${v} orders`} /></Q>
        <Q q="How are orders trending?"><TrendChart data={analyticsService.trend()} dataKey="orders" /></Q>
      </div>}

      {tab === "customers" && <div className="grid lg:grid-cols-2 gap-4">
        <div className="grid grid-cols-2 gap-3 lg:col-span-2 sm:grid-cols-4"><Kpi label="Returning rate" value={`${k.returningPct}%`} delta={k.changes.returningPct} /><Kpi label="New customers" value={fmt.int(k.newCustomers)} delta={5.2} /><Kpi label="Avg visits / customer" value="3.4" delta={2.1} /><Kpi label="Avg lifetime spend" value={fmt.money(286)} delta={4.8} /></div>
        <Q q="How many customers return?"><div className="grid grid-cols-[1fr_1.2fr] gap-4 items-center"><Donut data={analyticsService.newVsReturning(d.outlet, d.range).map((x, i) => ({ ...x, color: i === 0 ? "#D4AF37" : "#2e2e2e" }))} height={200} /><Legend data={analyticsService.newVsReturning(d.outlet, d.range).map((x, i) => ({ name: x.name, color: i === 0 ? "#D4AF37" : "#2e2e2e", label: fmt.int(x.value) }))} /></div></Q>
        <Q q="Which segments are growing?"><BarsChart data={[["New", 1120], ["Regular", 1860], ["VIP", 310], ["At Risk", 126], ["Lost", 940], ["High Spender", 456]].map(([name, v]) => ({ name, customers: v }))} xKey="name" yKey="customers" formatter={(v) => `${v} customers`} /></Q>
      </div>}

      {tab === "marketing" && <div className="grid lg:grid-cols-2 gap-4">
        <div className="grid grid-cols-2 gap-3 lg:col-span-2 sm:grid-cols-4"><Kpi label="Marketing revenue" value={fmt.money(k.marketingRevenue)} delta={k.changes.marketingRevenue} /><Kpi label="Ad spend" value={fmt.money(k.adSpend)} delta={k.changes.adSpend} /><Kpi label="ROAS" value={`${k.roas.toFixed(1)}x`} delta={k.changes.roas} /><Kpi label="Marketing ROI" value={`${marketingService.kpis().roi}x`} delta={6.3} /></div>
        <Q q="Which campaigns generated revenue?"><BarsChart data={marketingService.campaigns().map((c) => ({ name: c.name.split(" ")[0], revenue: c.revenue }))} xKey="name" yKey="revenue" /></Q>
        <Q q="Which ad platform returns the most?"><BarsChart data={adsService.all().map((a) => ({ name: a.name.replace(" Ads", ""), revenue: a.revenue }))} xKey="name" yKey="revenue" /></Q>
      </div>}

      {tab === "menu" && <div className="grid lg:grid-cols-2 gap-4">
        <Q q="Which menu items drive profit?" span><BarsChart data={menuService.matrix().sort((a, b) => b.revenue * b.margin - a.revenue * a.margin).slice(0, 8).map((m) => ({ name: m.name.split(" ")[0], profit: Math.round(m.revenue * m.margin) }))} xKey="name" yKey="profit" height={240} /></Q>
        <Q q="What sells the most?"><BarsChart data={[...menuService.matrix()].sort((a, b) => b.qty30 - a.qty30).slice(0, 6).map((m) => ({ name: m.name.split(" ")[0], qty: m.qty30 }))} xKey="name" yKey="qty" formatter={(v) => `${v} sold`} /></Q>
        <Q q="What has the best margin?"><BarsChart data={[...menuService.matrix()].sort((a, b) => b.margin - a.margin).slice(0, 6).map((m) => ({ name: m.name.split(" ")[0], margin: Math.round(m.margin * 100) }))} xKey="name" yKey="margin" formatter={(v) => `${v}%`} /></Q>
      </div>}

      {tab === "delivery" && <div className="grid lg:grid-cols-2 gap-4">
        <Q q="Which delivery platform brings the most revenue?"><BarsChart data={deliveryService.platforms().slice(0, 5)} xKey="name" yKey="revenue" /></Q>
        <Q q="How much do commissions cost?"><BarsChart data={deliveryService.platforms().slice(0, 5).map((p) => ({ name: p.name, commission: Math.round(p.revenue * p.commission / 100) }))} xKey="name" yKey="commission" /><p className="mt-3 text-xs text-[var(--text-2)]">Total commission this month: {fmt.money(deliveryService.platforms().reduce((s, p) => s + p.revenue * p.commission / 100, 0))}.</p></Q>
      </div>}

      {tab === "operations" && <div className="grid lg:grid-cols-2 gap-4">
        <div className="grid grid-cols-2 gap-3 lg:col-span-2 sm:grid-cols-4"><Kpi label="Avg prep time" value="14 min" delta={-6.2} /><Kpi label="Table turnover" value="2.6×" delta={3.1} /><Kpi label="Food cost" value="33%" delta={-1.2} /><Kpi label="Labour cost" value="23%" delta={0.4} /></div>
        <Q q="Where does revenue go?"><div className="grid grid-cols-[1fr_1.2fr] gap-4 items-center"><Donut data={[["COGS", 2780, "#3a3a3a"], ["Labour", 1960, "#555"], ["Rent", 890, "#2a2a2a"], ["Other", 600, "#1f1f1f"], ["Profit", 2190, "#D4AF37"]].map(([name, value, color]) => ({ name, value, color }))} height={200} /><Legend data={[["COGS", 2780, "#3a3a3a"], ["Labour", 1960, "#555"], ["Rent", 890, "#2a2a2a"], ["Other", 600, "#1f1f1f"], ["Profit", 2190, "#D4AF37"]].map(([name, v, color]) => ({ name, color, label: fmt.money(v) }))} /></div></Q>
        <Q q="Which station is slowest?"><BarsChart data={[["Kitchen", 15], ["Bar", 6], ["Dessert", 9]].map(([name, m]) => ({ name, minutes: m }))} xKey="name" yKey="minutes" formatter={(v) => `${v} min`} /></Q>
      </div>}

      {tab === "outlets" && <Outlets />}
    </div>
  );
}

const Outlets = () => {
  const [sel, setSel] = useState("All");
  const all = analyticsService.multiOutlet();
  const rows = sel === "All" ? all : all.filter((o) => o.name === sel);
  const t = rows.reduce((a, o) => ({ revenue: a.revenue + o.revenue, orders: a.orders + o.orders, profit: a.profit + o.profit }), { revenue: 0, orders: 0, profit: 0 });
  return (
    <div className="space-y-4" data-testid="outlets-view">
      <div className="flex items-center justify-between gap-3 flex-wrap"><p className="text-sm text-[var(--text-2)]">Executive view · last 30 days</p><Seg options={["All", ...all.map((o) => o.name)]} value={sel} onChange={setSel} testId="outlet-compare" /></div>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3"><Kpi label="Revenue" value={fmt.money(t.revenue)} delta={7.4} /><Kpi label="Orders" value={fmt.int(t.orders)} delta={5.9} /><Kpi label="Average order" value={fmt.money(t.revenue / t.orders, 2)} delta={1.4} /><Kpi label="Profit estimate" value={fmt.money(t.profit)} delta={8.8} /></div>
      <div className="grid lg:grid-cols-2 gap-4">
        <Panel title="Which outlet makes the most?"><BarsChart data={all} xKey="name" yKey="revenue" height={240} /></Panel>
        <Panel title="Outlet comparison"><Table testId="outlet-table" cols={["Outlet", "Revenue", "Orders", "Avg order", "Profit", "Retention", "ROAS"]} rows={rows.map((o) => ({ cells: [<span className="text-white font-medium">{o.name}</span>, fmt.money(o.revenue), fmt.int(o.orders), fmt.money(o.aov, 2), fmt.money(o.profit), `${o.retention}%`, `${o.roas}x`] }))} /></Panel>
      </div>
    </div>
  );
};
