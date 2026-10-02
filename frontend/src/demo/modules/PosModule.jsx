import { useMemo, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Check, Minus, Plus, Trash2 } from "lucide-react";
import { useDemo } from "../DemoContext";
import { Modal, Panel, Pill, Seg, DemoTag, Table, statusTone } from "../ui";
import { imgUrl, TABLES } from "@/data/demo";
import { paymentsService, posService, reservationsService, fmt } from "@/services";

export default function PosModule() {
  const d = useDemo();
  const tab = d.tab || "pos";
  return (
    <div className="space-y-6" data-testid="pos-module">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">{tab === "tables" ? "Table Management" : tab === "reservations" ? "Reservations" : "Point of Sale"}</h1><p className="text-sm muted mt-1">Sora Kitchen · {tab === "pos" ? "Counter 1" : "Orchard floor"}</p></div>
        <Seg options={[["pos", "POS"], ["tables", "Tables"], ["reservations", "Reservations"]]} value={tab} onChange={d.setTab} testId="pos-tab" />
      </div>
      {tab === "pos" && <Pos />}
      {tab === "tables" && <Tables />}
      {tab === "reservations" && <Reservations />}
    </div>
  );
}

const Pos = () => {
  const d = useDemo();
  const [cat, setCat] = useState("Popular");
  const [cart, setCart] = useState([]);
  const [mode, setMode] = useState("Dine-in");
  const [table, setTable] = useState("T3");
  const [discount, setDiscount] = useState(0);
  const [note, setNote] = useState("");
  const [split, setSplit] = useState(1);
  const [modItem, setModItem] = useState(null);
  const [pay, setPay] = useState(null); // null | 'choose' | 'processing' | 'done'
  const [method, setMethod] = useState("Card");
  const [receipt, setReceipt] = useState(null);

  const add = (m, mod) => {
    setCart((c) => {
      const key = m.id + (mod || "");
      const ex = c.find((x) => x.key === key);
      const extra = mod && /\+(\d+\.\d+)/.test(mod) ? Number(mod.match(/\+(\d+\.\d+)/)[1]) : 0;
      return ex ? c.map((x) => (x.key === key ? { ...x, qty: x.qty + 1 } : x)) : [...c, { key, id: m.id, name: m.name, price: m.price + extra, mod, qty: 1 }];
    });
    setModItem(null);
  };
  const setQty = (key, dq) => setCart((c) => c.map((x) => (x.key === key ? { ...x, qty: x.qty + dq } : x)).filter((x) => x.qty > 0));
  const sub = useMemo(() => cart.reduce((s, x) => s + x.price * x.qty, 0), [cart]);
  const disc = (sub * discount) / 100;
  const gst = (sub - disc) * 0.09;
  const total = sub - disc + gst;

  const doPay = async () => {
    setPay("processing");
    const r = await posService.pay();
    setReceipt({ ref: r.ref, items: cart, sub, disc, gst, total, method, mode, table, time: new Date().toLocaleTimeString("en-SG", { hour: "2-digit", minute: "2-digit" }) });
    d.addOrder({ id: `${mode === "Dine-in" ? "DI" : "TA"}-${Math.floor(1050 + Math.random() * 900)}`, channel: mode, items: cart.map((x) => [x.name, x.qty]), total, status: "new", time: "Just now", outlet: d.outlet === "all" ? "orchard" : d.outlet, table: mode === "Dine-in" ? table : undefined, station: "Kitchen" });
    setPay("done");
  };
  const reset = () => { setCart([]); setDiscount(0); setNote(""); setSplit(1); setPay(null); setReceipt(null); };

  return (
    <div className="grid lg:grid-cols-[1fr_380px] gap-4" data-testid="pos-screen">
      <div className="space-y-4">
        <Seg options={posService.categories()} value={cat} onChange={setCat} testId="pos-cat" />
        <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-4 gap-3">
          {posService.byCategory(cat).map((m) => (
            <button key={m.id} onClick={() => (m.mods?.length ? setModItem(m) : add(m))} className="card overflow-hidden text-left hover:border-[var(--line-gold)] transition-colors group" data-testid={`pos-item-${m.id}`}>
              <div className="aspect-[4/3] overflow-hidden bg-[var(--bg-2)]"><img src={imgUrl(m.img)} alt={m.name} loading="lazy" className="h-full w-full object-cover opacity-90 group-hover:scale-[1.04] transition-transform duration-500" /></div>
              <div className="p-3"><p className="text-sm font-semibold leading-tight">{m.name}</p><p className="text-xs text-[var(--gold-2)] num mt-1">{fmt.money(m.price, 2)}</p></div>
            </button>
          ))}
        </div>
      </div>

      <Panel className="lg:sticky lg:top-24 self-start" title="Current order" right={<DemoTag>Simulation</DemoTag>} testId="pos-cart">
        <div className="flex flex-wrap gap-2 mb-4">
          <Seg options={["Dine-in", "Takeaway"]} value={mode} onChange={setMode} testId="pos-mode" />
          {mode === "Dine-in" && <select value={table} onChange={(e) => setTable(e.target.value)} className="input h-8 w-auto text-xs appearance-none pr-7 bg-[var(--bg-2)]" data-testid="pos-table-select">{TABLES.filter((t) => t.status === "Available").map((t) => <option key={t.id} className="bg-[#111]">{t.id}</option>)}</select>}
        </div>
        {cart.length === 0 ? <p className="py-10 text-center text-sm muted">Tap an item to add it.</p> : (
          <ul className="divide-y divide-white/[0.06]">
            <AnimatePresence initial={false}>
              {cart.map((x) => (
                <motion.li key={x.key} layout initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="py-3 flex items-center gap-3 text-sm" data-testid={`cart-line-${x.id}`}>
                  <div className="flex-1 min-w-0"><p className="font-medium truncate">{x.name}</p>{x.mod && <p className="text-[11px] muted truncate">{x.mod}</p>}</div>
                  <div className="flex items-center gap-1.5"><button onClick={() => setQty(x.key, -1)} className="h-7 w-7 rounded-full border border-white/10 grid place-items-center hover:bg-white/5" aria-label="Decrease" data-testid={`cart-dec-${x.id}`}><Minus size={12} /></button><span className="w-5 text-center num">{x.qty}</span><button onClick={() => setQty(x.key, 1)} className="h-7 w-7 rounded-full border border-white/10 grid place-items-center hover:bg-white/5" aria-label="Increase" data-testid={`cart-inc-${x.id}`}><Plus size={12} /></button></div>
                  <p className="w-16 text-right num font-semibold">{fmt.money(x.price * x.qty, 2)}</p>
                  <button onClick={() => setQty(x.key, -x.qty)} className="text-[var(--text-3)] hover:text-[var(--err)]" aria-label="Remove" data-testid={`cart-remove-${x.id}`}><Trash2 size={14} /></button>
                </motion.li>
              ))}
            </AnimatePresence>
          </ul>
        )}
        <div className="mt-4 grid grid-cols-2 gap-2">
          <label className="text-xs muted">Discount %<input type="number" min={0} max={50} value={discount} onChange={(e) => setDiscount(Number(e.target.value))} className="input h-9 mt-1 num" data-testid="pos-discount-input" /></label>
          <label className="text-xs muted">Split bill<input type="number" min={1} max={8} value={split} onChange={(e) => setSplit(Math.max(1, Number(e.target.value)))} className="input h-9 mt-1 num" data-testid="pos-split-input" /></label>
        </div>
        <input className="input h-9 mt-2 text-xs" placeholder="Order notes (e.g. no onions)" value={note} onChange={(e) => setNote(e.target.value)} data-testid="pos-note-input" />
        <div className="mt-4 space-y-1 text-sm">
          <Row k="Subtotal" v={fmt.money(sub, 2)} /><Row k={`Discount (${discount}%)`} v={`-${fmt.money(disc, 2)}`} /><Row k="GST 9%" v={fmt.money(gst, 2)} />
          <div className="flex justify-between pt-2 border-t border-white/[0.08] font-bold text-base"><span>Total</span><span className="num" data-testid="pos-total">{fmt.money(total, 2)}</span></div>
          {split > 1 && <p className="text-xs muted text-right num">{split} ways · {fmt.money(total / split, 2)} each</p>}
        </div>
        <button disabled={!cart.length} onClick={() => setPay("choose")} className="btn-gold btn-md w-full mt-4" data-testid="pos-checkout-btn">Charge {fmt.money(total, 2)}</button>
      </Panel>

      <Modal open={!!modItem} onClose={() => setModItem(null)} title={modItem?.name} testId="pos-modifier-modal">
        <p className="text-xs muted mb-3">Choose a modifier or add as is.</p>
        <div className="grid gap-2">{modItem?.mods.map((m) => <button key={m} onClick={() => add(modItem, m)} className="btn-ghost btn-md justify-between" data-testid="pos-modifier-option">{m}</button>)}<button onClick={() => add(modItem)} className="btn-gold btn-md" data-testid="pos-modifier-plain">Add {modItem?.name}</button></div>
      </Modal>

      <Modal open={!!pay} onClose={pay === "processing" ? () => {} : reset} title={pay === "done" ? "Receipt" : "Checkout"} testId="pos-pay-modal">
        {pay === "choose" && (
          <>
            <p className="text-3xl font-extrabold num">{fmt.money(total, 2)}</p>
            <div className="mt-5 grid grid-cols-2 gap-2">{paymentsService.methods().map((m) => <button key={m} onClick={() => setMethod(m)} className={`h-12 rounded-xl border text-sm font-medium transition-colors ${method === m ? "border-[var(--gold)] bg-[var(--gold)]/10" : "border-white/10 hover:border-white/25"}`} data-testid={`pay-method-${m.toLowerCase()}`}>{m}</button>)}</div>
            <button onClick={doPay} className="btn-gold btn-md w-full mt-5" data-testid="pos-pay-btn">Pay with {method}</button>
          </>
        )}
        {pay === "processing" && <div className="py-10 text-center" data-testid="pos-processing"><div className="mx-auto h-10 w-10 rounded-full border-2 border-white/10 border-t-[var(--gold)] animate-spin" /><p className="mt-5 text-sm">Processing…</p></div>}
        {pay === "done" && receipt && (
          <div data-testid="pos-receipt">
            <div className="flex items-center gap-3 text-[var(--ok)] mb-5"><span className="h-8 w-8 rounded-full bg-[var(--ok)]/15 grid place-items-center"><Check size={16} /></span><p className="font-semibold">Payment Successful ✓</p></div>
            <div className="rounded-xl border border-dashed border-white/15 p-5 text-sm font-mono text-[13px]">
              <p className="font-bold text-center">SORA KITCHEN</p><p className="text-center text-xs muted">Orchard · {receipt.time} · {receipt.ref}</p>
              <p className="text-xs muted text-center mt-1">{receipt.mode}{receipt.mode === "Dine-in" ? ` · Table ${receipt.table}` : ""}</p>
              <div className="my-4 border-t border-dashed border-white/15" />
              {receipt.items.map((x) => <div key={x.key} className="flex justify-between"><span>{x.qty}× {x.name}</span><span className="num">{fmt.money(x.price * x.qty, 2)}</span></div>)}
              <div className="my-4 border-t border-dashed border-white/15" />
              <Row k="Subtotal" v={fmt.money(receipt.sub, 2)} /><Row k="Discount" v={`-${fmt.money(receipt.disc, 2)}`} /><Row k="GST 9%" v={fmt.money(receipt.gst, 2)} />
              <div className="flex justify-between font-bold mt-2"><span>TOTAL</span><span className="num">{fmt.money(receipt.total, 2)}</span></div>
              <p className="text-xs muted mt-3">Paid by {receipt.method} · Simulated transaction</p>
            </div>
            <button onClick={reset} className="btn-gold btn-md w-full mt-5" data-testid="pos-new-order-btn">New order</button>
          </div>
        )}
      </Modal>
    </div>
  );
};
const Row = ({ k, v }) => <div className="flex justify-between text-[var(--text-2)]"><span>{k}</span><span className="num">{v}</span></div>;

const Tables = () => {
  const d = useDemo();
  const [tables, setTables] = useState(TABLES);
  const [sel, setSel] = useState(null);
  const tone = { Available: "ok", Occupied: "err", Reserved: "warn", Billing: "warn" };
  const update = (id, patch, msg) => { setTables((ts) => ts.map((t) => (t.id === id ? { ...t, ...patch } : t))); setSel(null); d.notify(msg); };
  return (
    <>
      <div className="flex flex-wrap gap-3 text-xs">{Object.entries(tone).map(([k, t]) => <Pill key={k} tone={t}>{k} · {tables.filter((x) => x.status === k).length}</Pill>)}</div>
      <div className="card p-6 grid grid-cols-3 sm:grid-cols-5 gap-4" data-testid="floor-plan">
        {tables.map((t) => (
          <button key={t.id} onClick={() => setSel(t)} className={`aspect-square rounded-2xl border-2 grid place-items-center text-center transition-transform hover:scale-[1.03] ${{ Available: "border-[rgba(111,207,151,0.4)]", Occupied: "border-[var(--gold)] bg-[var(--gold)]/10", Reserved: "border-[rgba(242,184,75,0.5)] border-dashed", Billing: "border-white/40" }[t.status]}`} data-testid={`table-${t.id}`}>
            <div><p className="font-bold">{t.id}</p><p className="text-[10px] muted">{t.seats} seats</p><p className="text-[10px] mt-1">{t.status}</p></div>
          </button>
        ))}
      </div>
      <Modal open={!!sel} onClose={() => setSel(null)} title={sel ? `Table ${sel.id}` : ""} testId="table-modal">
        {sel && (
          <div className="space-y-4 text-sm">
            <div className="flex items-center gap-2"><Pill tone={tone[sel.status]}>{sel.status}</Pill><span className="muted">{sel.seats} seats</span></div>
            <div className="grid grid-cols-2 gap-3">{[["Guests", sel.guests ?? "—"], ["Time seated", sel.since ?? "—"], ["Order", sel.order ?? "—"], ["Bill", sel.bill ? fmt.money(sel.bill, 2) : "—"]].map(([k, v]) => <div key={k} className="card-2 p-3"><p className="text-[10px] uppercase tracking-wider muted">{k}</p><p className="font-semibold num mt-1">{v}</p></div>)}</div>
            {sel.note && <p className="text-xs text-[var(--text-2)]">Notes: {sel.note}</p>}
            <div className="grid grid-cols-2 gap-2 pt-2">
              {sel.status === "Available" && <><button className="btn-gold btn-sm" onClick={() => update(sel.id, { status: "Occupied", guests: 2, since: "0 min", bill: 0 }, `${sel.id} seated`)} data-testid="table-seat-btn">Seat guests</button><button className="btn-ghost btn-sm" onClick={() => update(sel.id, { status: "Reserved", note: "Walk-in hold" }, `${sel.id} reserved`)} data-testid="table-reserve-btn">Reserve</button></>}
              {sel.status === "Occupied" && <><button className="btn-gold btn-sm" onClick={() => update(sel.id, { status: "Billing" }, `${sel.id} bill requested`)} data-testid="table-bill-btn">Request bill</button><button className="btn-ghost btn-sm" onClick={() => update(sel.id, { status: "Available", guests: undefined, since: undefined, bill: undefined, order: undefined }, `${sel.id} moved to ${tables.find((t) => t.status === "Available")?.id || "another table"}`)} data-testid="table-move-btn">Move table</button><button className="btn-ghost btn-sm col-span-2" onClick={() => update(sel.id, { seats: sel.seats + 2 }, `${sel.id} merged with adjacent table`)} data-testid="table-merge-btn">Merge table</button></>}
              {sel.status === "Billing" && <button className="btn-gold btn-sm col-span-2" onClick={() => update(sel.id, { status: "Available", guests: undefined, since: undefined, bill: undefined, order: undefined }, `${sel.id} checked out`)} data-testid="table-checkout-btn">Checkout</button>}
              {sel.status === "Reserved" && <><button className="btn-gold btn-sm" onClick={() => update(sel.id, { status: "Occupied", guests: sel.guests || 2, since: "0 min", bill: 0 }, `${sel.id} guests arrived`)} data-testid="table-arrive-btn">Guests arrived</button><button className="btn-ghost btn-sm" onClick={() => update(sel.id, { status: "Available", note: undefined }, `${sel.id} reservation released`)} data-testid="table-release-btn">Release</button></>}
            </div>
          </div>
        )}
      </Modal>
    </>
  );
};

const Reservations = () => {
  const d = useDemo();
  const [list, setList] = useState(reservationsService.list());
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ time: "19:00", customer: "", party: 2, table: "T8", notes: "" });
  const create = (e) => { e.preventDefault(); setList((l) => [{ id: `rs${l.length + 1}`, ...f, status: "Confirmed" }, ...l]); setOpen(false); d.notify("Reservation created"); setF({ time: "19:00", customer: "", party: 2, table: "T8", notes: "" }); };
  const advance = (r) => setList((l) => l.map((x) => (x.id === r.id ? { ...x, status: { Confirmed: "Arrived", Arrived: "Seated" }[x.status] || x.status } : x)));
  return (
    <>
      <div className="flex items-center justify-between gap-3 flex-wrap"><div className="flex gap-2 flex-wrap">{["Confirmed", "Arrived", "Seated", "Cancelled", "No-show"].map((s) => <Pill key={s} tone={statusTone(s)}>{s} · {list.filter((x) => x.status === s).length}</Pill>)}</div><button className="btn-gold btn-sm" onClick={() => setOpen(true)} data-testid="reservation-new-btn">New reservation</button></div>
      <Panel title="Today" sub="Click Confirmed → Arrived → Seated">
        <Table testId="reservations-table" cols={["Time", "Customer", "Party", "Table", "Status", "Notes"]} onRow={advance} rows={list.map((r) => ({ raw: r, cells: [r.time, <span className="text-white font-medium">{r.customer}</span>, r.party, r.table, <Pill tone={statusTone(r.status)}>{r.status}</Pill>, <span className="muted">{r.notes || "—"}</span>] }))} />
      </Panel>
      <Modal open={open} onClose={() => setOpen(false)} title="New reservation" testId="reservation-modal">
        <form onSubmit={create} className="grid grid-cols-2 gap-3">
          <input className="input" placeholder="Customer name" required value={f.customer} onChange={(e) => setF({ ...f, customer: e.target.value })} data-testid="reservation-name-input" />
          <input className="input" type="time" value={f.time} onChange={(e) => setF({ ...f, time: e.target.value })} data-testid="reservation-time-input" />
          <input className="input num" type="number" min={1} max={12} value={f.party} onChange={(e) => setF({ ...f, party: Number(e.target.value) })} data-testid="reservation-party-input" />
          <select className="input appearance-none" value={f.table} onChange={(e) => setF({ ...f, table: e.target.value })}>{TABLES.map((t) => <option key={t.id} className="bg-[#111]">{t.id}</option>)}</select>
          <input className="input col-span-2" placeholder="Notes" value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} />
          <button className="btn-gold btn-md col-span-2" data-testid="reservation-submit-btn">Create reservation</button>
        </form>
      </Modal>
    </>
  );
};
