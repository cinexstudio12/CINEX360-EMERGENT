import { useState } from "react";
import { AnimatePresence, LayoutGroup, motion } from "framer-motion";
import { ArrowRightLeft, Combine, Users, X } from "lucide-react";
import { useDemo } from "../DemoContext";
import { Modal, Pill } from "../ui";
import { TABLES } from "@/data/demo";
import { fmt } from "@/services";

const TONE = { Available: "ok", Occupied: "err", Reserved: "warn", Billing: "warn" };
const BORDER = { Available: "border-[rgba(111,207,151,0.4)]", Occupied: "border-[var(--gold)] bg-[var(--gold)]/10", Reserved: "border-[rgba(242,184,75,0.5)] border-dashed", Billing: "border-white/40" };
const EMPTY = { guests: undefined, since: undefined, bill: undefined, order: undefined, note: undefined };

export const TablesFloor = () => {
  const d = useDemo();
  const [tables, setTables] = useState(TABLES);
  const [sel, setSel] = useState(null);
  const [mode, setMode] = useState(null); // { type: 'move' | 'merge', from }
  const visible = tables.filter((t) => !t.hiddenBy);
  const patch = (id, p) => setTables((ts) => ts.map((t) => (t.id === id ? { ...t, ...p } : t)));
  const act = (id, p, msg) => { patch(id, p); setSel(null); d.notify(msg); };

  const canTarget = (t) => mode && t.id !== mode.from && (mode.type === "move" ? t.status === "Available" : t.status !== "Reserved" && !t.merged);

  const onTable = (t) => {
    if (!mode) return setSel(t);
    if (!canTarget(t)) return;
    const from = tables.find((x) => x.id === mode.from);
    if (mode.type === "move") {
      setTables((ts) => ts.map((x) => (x.id === from.id ? { ...x, ...EMPTY, status: "Available" } : x.id === t.id ? { ...x, status: from.status, guests: from.guests, since: from.since, bill: from.bill, order: from.order } : x)));
      d.notify(`${from.id} moved to ${t.id}`);
    } else {
      setTables((ts) => ts.map((x) => (x.id === from.id ? { ...x, merged: [...(x.merged || []), t.id], seats: x.seats + t.seats, guests: (x.guests || 0) + (t.guests || 0), bill: (x.bill || 0) + (t.bill || 0), status: x.status === "Available" ? t.status : x.status, order: x.order || t.order, since: x.since || t.since } : x.id === t.id ? { ...x, hiddenBy: from.id } : x)));
      d.notify(`${from.id} merged with ${t.id}`);
    }
    setMode(null);
  };

  const unmerge = (t) => {
    setTables((ts) => ts.map((x) => (x.id === t.id ? { ...x, merged: undefined, seats: TABLES.find((o) => o.id === t.id).seats } : t.merged.includes(x.id) ? { ...x, hiddenBy: undefined, ...EMPTY, status: "Available", seats: TABLES.find((o) => o.id === x.id).seats } : x)));
    setSel(null); d.notify(`${t.id} split back into separate tables`);
  };

  return (
    <>
      <div className="flex flex-wrap items-center gap-3 text-xs">{Object.entries(TONE).map(([k, t]) => <Pill key={k} tone={t}>{k} · {visible.filter((x) => x.status === k).length}</Pill>)}</div>
      <AnimatePresence>
        {mode && (
          <motion.div initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} className="rounded-xl border border-[var(--line-gold)] bg-[rgba(212,175,55,0.06)] px-4 py-3 flex items-center justify-between gap-3 text-sm" data-testid="floor-mode-banner">
            <p className="flex items-center gap-2">{mode.type === "move" ? <ArrowRightLeft size={15} className="text-[var(--gold)]" /> : <Combine size={15} className="text-[var(--gold)]" />}{mode.type === "move" ? `Select an available table to move ${mode.from} to` : `Select a table to merge with ${mode.from}`}</p>
            <button onClick={() => setMode(null)} className="btn-ghost btn-sm" data-testid="floor-mode-cancel"><X size={13} /> Cancel</button>
          </motion.div>
        )}
      </AnimatePresence>

      <LayoutGroup>
        <motion.div layout className="card p-6 grid grid-cols-3 sm:grid-cols-5 gap-4" data-testid="floor-plan">
          <AnimatePresence initial={false}>
            {visible.map((t) => {
              const target = canTarget(t);
              return (
                <motion.button
                  layout key={t.id} initial={{ opacity: 0, scale: 0.8 }} animate={{ opacity: mode && !target && t.id !== mode.from ? 0.35 : 1, scale: 1 }} exit={{ opacity: 0, scale: 0.6 }}
                  transition={{ type: "spring", stiffness: 260, damping: 26 }} whileHover={{ scale: 1.03 }} whileTap={{ scale: 0.97 }}
                  onClick={() => onTable(t)}
                  className={`relative aspect-square rounded-2xl border-2 grid place-items-center text-center ${t.merged ? "col-span-2 !aspect-auto min-h-[112px]" : ""} ${BORDER[t.status]} ${target ? "ring-2 ring-[var(--gold)] ring-offset-2 ring-offset-[var(--bg-1)]" : ""} ${mode?.from === t.id ? "border-white" : ""}`}
                  data-testid={`table-${t.id}`}>
                  <div>
                    <p className="font-bold">{t.id}{t.merged ? ` + ${t.merged.join(" + ")}` : ""}</p>
                    <p className="text-[10px] muted">{t.seats} seats</p>
                    <p className="text-[10px] mt-1">{t.status}</p>
                  </div>
                  <AnimatePresence>
                    {t.guests > 0 && (
                      <motion.span layoutId={`party-${t.order || t.id}`} initial={{ opacity: 0, scale: 0.6 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.6 }} transition={{ type: "spring", stiffness: 300, damping: 28 }} className="absolute -top-2 -right-2 h-7 min-w-7 px-1.5 rounded-full bg-[var(--gold)] text-black text-[11px] font-bold grid place-items-center shadow-lg" data-testid={`party-${t.id}`}>
                        <span className="flex items-center gap-1"><Users size={11} />{t.guests}</span>
                      </motion.span>
                    )}
                  </AnimatePresence>
                  {t.merged && <span className="absolute -top-2 left-3 tag-gold bg-[var(--bg-1)]">Merged</span>}
                </motion.button>
              );
            })}
          </AnimatePresence>
        </motion.div>
      </LayoutGroup>
      <p className="text-xs muted">Tap a table for details. Move and merge animate guests across the floor plan.</p>

      <Modal open={!!sel} onClose={() => setSel(null)} title={sel ? `Table ${sel.id}${sel.merged ? ` + ${sel.merged.join(" + ")}` : ""}` : ""} testId="table-modal">
        {sel && (
          <div className="space-y-4 text-sm">
            <div className="flex items-center gap-2"><Pill tone={TONE[sel.status]}>{sel.status}</Pill><span className="muted">{sel.seats} seats</span>{sel.merged && <Pill tone="gold">Merged</Pill>}</div>
            <div className="grid grid-cols-2 gap-3">{[["Guests", sel.guests ?? "—"], ["Time seated", sel.since ?? "—"], ["Order", sel.order ?? "—"], ["Bill", sel.bill ? fmt.money(sel.bill, 2) : "—"]].map(([k, v]) => <div key={k} className="card-2 p-3"><p className="text-[10px] uppercase tracking-wider muted">{k}</p><p className="font-semibold num mt-1">{v}</p></div>)}</div>
            {sel.note && <p className="text-xs text-[var(--text-2)]">Notes: {sel.note}</p>}
            <div className="grid grid-cols-2 gap-2 pt-2">
              {sel.status === "Available" && <><button className="btn-gold btn-sm" onClick={() => act(sel.id, { status: "Occupied", guests: 2, since: "0 min", bill: 0, order: `DI-${Math.floor(1100 + Math.random() * 800)}` }, `${sel.id} seated`)} data-testid="table-seat-btn">Seat guests</button><button className="btn-ghost btn-sm" onClick={() => act(sel.id, { status: "Reserved", note: "Walk-in hold" }, `${sel.id} reserved`)} data-testid="table-reserve-btn">Reserve</button></>}
              {sel.status === "Occupied" && <><button className="btn-gold btn-sm" onClick={() => act(sel.id, { status: "Billing" }, `${sel.id} bill requested`)} data-testid="table-bill-btn">Request bill</button><button className="btn-ghost btn-sm" onClick={() => { setMode({ type: "move", from: sel.id }); setSel(null); }} data-testid="table-move-btn"><ArrowRightLeft size={13} /> Move table</button></>}
              {(sel.status === "Occupied" || sel.status === "Available") && !sel.merged && <button className="btn-ghost btn-sm col-span-2" onClick={() => { setMode({ type: "merge", from: sel.id }); setSel(null); }} data-testid="table-merge-btn"><Combine size={13} /> Merge with another table</button>}
              {sel.merged && <button className="btn-ghost btn-sm col-span-2" onClick={() => unmerge(sel)} data-testid="table-unmerge-btn">Split tables</button>}
              {sel.status === "Billing" && <button className="btn-gold btn-sm col-span-2" onClick={() => act(sel.id, { ...EMPTY, status: "Available" }, `${sel.id} checked out`)} data-testid="table-checkout-btn">Checkout</button>}
              {sel.status === "Reserved" && <><button className="btn-gold btn-sm" onClick={() => act(sel.id, { status: "Occupied", guests: sel.guests || 2, since: "0 min", bill: 0, order: `DI-${Math.floor(1100 + Math.random() * 800)}` }, `${sel.id} guests arrived`)} data-testid="table-arrive-btn">Guests arrived</button><button className="btn-ghost btn-sm" onClick={() => act(sel.id, { status: "Available", note: undefined }, `${sel.id} reservation released`)} data-testid="table-release-btn">Release</button></>}
            </div>
          </div>
        )}
      </Modal>
    </>
  );
};
