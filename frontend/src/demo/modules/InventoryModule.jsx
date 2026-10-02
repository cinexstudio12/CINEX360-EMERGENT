import { useState } from "react";
import { useDemo } from "../DemoContext";
import { Kpi, Panel, Pill, Seg, DemoTag, Table, statusTone } from "../ui";
import { inventoryService, fmt } from "@/services";

export default function InventoryModule() {
  const d = useDemo();
  const [filter, setFilter] = useState("All");
  const [items, setItems] = useState(inventoryService.list());
  const list = items.filter((i) => filter === "All" || i.status === filter);
  const count = (s) => items.filter((i) => i.status === s).length;
  const reorder = (i) => { setItems((xs) => xs.map((x) => (x.name === i.name ? { ...x, status: "OK", stock: `${i.reorder * 2} (ordered)` } : x))); d.notify(`Purchase order sent to ${i.supplier} (simulation)`); };

  return (
    <div className="space-y-6" data-testid="inventory-module">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Inventory</h1><p className="text-sm muted mt-1">Orders automatically reduce ingredient inventory.</p></div>
        <DemoTag />
      </div>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3"><Kpi label="Ingredients tracked" value={items.length} testId="inv-kpi-total" /><Kpi label="Low Stock" value={count("Low Stock")} testId="inv-kpi-low" /><Kpi label="Out of Stock" value={count("Out of Stock")} testId="inv-kpi-out" /><Kpi label="High Waste" value={count("High Waste")} testId="inv-kpi-waste" /></div>
      <div className="rounded-xl border border-white/[0.08] p-4 flex flex-col sm:flex-row sm:items-center gap-3 text-sm" data-testid="inventory-link">
        <span className="flex items-center gap-2 text-[var(--ok)] text-xs"><span className="h-1.5 w-1.5 rounded-full bg-[var(--ok)] pulse-dot" />Live link</span>
        <p className="text-[var(--text-2)]">Today's {d.orders.filter((o) => o.status !== "completed").length} open orders will consume <span className="text-white num">{d.orders.reduce((s, o) => s + o.items.filter(([n]) => /Burger/.test(n)).reduce((a, [, q]) => a + q, 0), 0)}</span> patties and <span className="text-white num">{d.orders.reduce((s, o) => s + o.items.filter(([n]) => /Burger/.test(n)).reduce((a, [, q]) => a + q, 0), 0)}</span> brioche buns when completed.</p>
      </div>
      <Panel title="Stock levels" sub="Click Reorder on low or out-of-stock items" right={<Seg options={["All", "Low Stock", "Out of Stock", "High Waste", "OK"]} value={filter} onChange={setFilter} testId="inventory-filter" />}>
        <Table testId="inventory-table" cols={["Ingredient", "Current stock", "Usage", "Unit cost", "Reorder level", "Supplier", "Status", ""]} rows={list.map((i) => ({ cells: [<span className="text-white font-medium">{i.name}</span>, i.stock, i.usage, fmt.money(i.cost, 2), i.reorder, i.supplier, <Pill tone={statusTone(i.status)}>{i.status}</Pill>, i.status === "Low Stock" || i.status === "Out of Stock" ? <button className="btn-gold btn-sm" onClick={() => reorder(i)} data-testid={`inv-reorder-${i.name.split(" ")[0].toLowerCase()}`}>Reorder</button> : i.status === "High Waste" ? <button className="btn-ghost btn-sm" onClick={() => d.notify("Reduced avocado order by 30% (simulation)")} data-testid="inv-reduce-btn">Reduce order</button> : null] }))}
          mobileCard={(r) => <div className="flex items-center justify-between"><div><p className="font-medium">{r.cells[0]}</p><p className="text-xs muted">{r.cells[1]} · {r.cells[5]}</p></div>{r.cells[6]}</div>} />
      </Panel>
    </div>
  );
}
