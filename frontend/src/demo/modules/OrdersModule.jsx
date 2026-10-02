import { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { useDemo } from "../DemoContext";
import { Kpi, Panel, Pill, Seg, DemoTag, Empty, Table, statusTone } from "../ui";
import { BarsChart } from "../Charts";
import { deliveryService, fmt } from "@/services";

const STATUS = [["all", "All"], ["new", "New"], ["preparing", "Preparing"], ["ready", "Ready"], ["completed", "Completed"]];
const NEXT_LABEL = { new: "Accept", preparing: "Ready", ready: "Complete" };

export default function OrdersModule() {
  const d = useDemo();
  const tab = d.tab || "orders";
  return (
    <div className="space-y-6" data-testid="orders-module">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">{tab === "kds" ? "Kitchen Display" : tab === "delivery" ? "Delivery Hub" : "Unified Orders"}</h1><p className="text-sm muted mt-1">{tab === "delivery" ? "Stop managing five delivery tablets." : "Every order. One screen."}</p></div>
        <Seg options={[["orders", "Orders"], ["kds", "Kitchen Display"], ["delivery", "Delivery Hub"]]} value={tab} onChange={d.setTab} testId="orders-tab" />
      </div>
      {tab === "orders" && <OrderList />}
      {tab === "kds" && <Kds />}
      {tab === "delivery" && <DeliveryHub />}
    </div>
  );
}

const OrderList = () => {
  const d = useDemo();
  const [status, setStatus] = useState("all");
  const list = d.orders.filter((o) => (d.outlet === "all" || o.outlet === d.outlet) && (status === "all" || o.status === status));
  return (
    <>
      <div className="flex items-center justify-between gap-3 flex-wrap"><Seg options={STATUS} value={status} onChange={setStatus} testId="order-status-tab" /><DemoTag>Simulation</DemoTag></div>
      {list.length === 0 ? <Empty text="No orders in this status." /> : (
        <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-3">
          <AnimatePresence>
            {list.map((o) => (
              <motion.div key={o.id} layout initial={{ opacity: 0, scale: 0.98 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.98 }} className="card p-5 flex flex-col" data-testid={`order-card-${o.id}`}>
                <div className="flex items-start justify-between gap-3"><div><p className="text-xs text-[var(--gold-2)]">{o.channel}{o.table ? ` · ${o.table}` : ""}</p><p className="font-bold num">#{o.id}</p></div><Pill tone={statusTone(o.status)}>{o.status}</Pill></div>
                <ul className="mt-3 space-y-1 text-sm text-[var(--text-2)] flex-1">{o.items.map(([n, q]) => <li key={n}>{q}× {n}</li>)}</ul>
                <div className="mt-4 flex items-center justify-between"><p className="text-xs muted">{o.time}</p><p className="font-bold num">{fmt.money(o.total, 2)}</p></div>
                {o.status !== "completed" && <button onClick={() => { d.advanceOrder(o.id); d.notify(`#${o.id} → ${NEXT_LABEL[o.status] === "Accept" ? "Preparing" : NEXT_LABEL[o.status]}`); }} className={`${o.status === "new" ? "btn-gold" : "btn-ghost"} btn-sm mt-4`} data-testid={`order-advance-${o.id}`}>{NEXT_LABEL[o.status]}</button>}
              </motion.div>
            ))}
          </AnimatePresence>
        </div>
      )}
    </>
  );
};

const Kds = () => {
  const d = useDemo();
  const [station, setStation] = useState("All");
  const cols = [["new", "New"], ["preparing", "Preparing"], ["ready", "Ready"]];
  return (
    <>
      <div className="flex items-center justify-between gap-3 flex-wrap"><Seg options={["All", "Kitchen", "Bar", "Dessert"]} value={station} onChange={setStation} testId="kds-station" /><p className="text-xs muted">Click a card to move it forward</p></div>
      <div className="grid md:grid-cols-3 gap-4">
        {cols.map(([s, label]) => {
          const list = d.orders.filter((o) => o.status === s && (station === "All" || o.station === station) && (d.outlet === "all" || o.outlet === d.outlet));
          return (
            <div key={s} className="card p-4 min-h-[260px]" data-testid={`kds-col-${s}`}>
              <div className="flex items-center justify-between mb-3"><p className="text-xs uppercase tracking-[0.18em] font-semibold">{label}</p><span className="text-xs muted num">{list.length}</span></div>
              <div className="space-y-2">
                <AnimatePresence>
                  {list.map((o) => (
                    <motion.button layout key={o.id} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => d.advanceOrder(o.id)} className="w-full text-left card-2 p-3 hover:border-[var(--line-gold)] transition-colors" data-testid={`kds-card-${o.id}`}>
                      <div className="flex justify-between text-xs"><span className="text-[var(--gold-2)]">{o.channel}</span><span className="muted">{o.time}</span></div>
                      <p className="text-sm font-semibold num mt-1">#{o.id} <span className="muted font-normal">· {o.station}</span></p>
                      <ul className="mt-1 text-xs text-[var(--text-2)]">{o.items.map(([n, q]) => <li key={n}>{q}× {n}</li>)}</ul>
                    </motion.button>
                  ))}
                </AnimatePresence>
              </div>
            </div>
          );
        })}
      </div>
    </>
  );
};

const DeliveryHub = () => {
  const p = deliveryService.platforms();
  const tot = p.reduce((a, x) => ({ rev: a.rev + x.revenue, ord: a.ord + x.orders, com: a.com + x.revenue * (x.commission / 100) }), { rev: 0, ord: 0, com: 0 });
  return (
    <>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Kpi label="Delivery revenue (30d)" value={fmt.money(tot.rev)} testId="del-kpi-rev" /><Kpi label="Orders" value={fmt.int(tot.ord)} testId="del-kpi-orders" /><Kpi label="Commission paid" value={fmt.money(tot.com)} testId="del-kpi-com" /><Kpi label="Average order" value={fmt.money(tot.rev / tot.ord, 2)} testId="del-kpi-aov" />
      </div>
      <div className="grid lg:grid-cols-[1.2fr_1fr] gap-4">
        <Panel title="Platform comparison" sub="Last 30 days · all outlets" right={<DemoTag>Simulated</DemoTag>}>
          <Table testId="delivery-table" cols={["Platform", "Revenue", "Orders", "Avg order", "Commission", "Cancellation", "Prep time"]} rows={p.map((x) => ({ cells: [<span className="font-medium text-white">{x.name}</span>, fmt.money(x.revenue), fmt.int(x.orders), fmt.money(x.revenue / x.orders, 2), `${x.commission}%`, `${x.cancel}%`, `${x.prep} min`] }))} />
        </Panel>
        <Panel title="Revenue by platform" sub="Which platform brings the most?"><BarsChart data={p.slice(0, 5)} xKey="name" yKey="revenue" height={260} /><p className="mt-4 text-xs text-[var(--text-2)] leading-relaxed">After commission, GrabFood nets {fmt.money(12480 * 0.7)}. Shifting 8% of this volume to direct ordering would save an estimated {fmt.money(12480 * 0.08 * 0.3)}/month.</p></Panel>
      </div>
    </>
  );
};
