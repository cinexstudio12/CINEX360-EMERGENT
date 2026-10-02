import { useState } from "react";
import { AnimatePresence, LayoutGroup, motion } from "framer-motion";
import { GripVertical } from "lucide-react";
import { useDemo } from "../DemoContext";

const COLS = [["new", "New"], ["preparing", "Preparing"], ["ready", "Ready"]];
const STATIONS = ["All", "Kitchen", "Bar", "Dessert"];

export const Kds = () => {
  const d = useDemo();
  const [station, setStation] = useState("All");
  const [dragging, setDragging] = useState(null);
  const [over, setOver] = useState(null);

  const onDragStart = (e, id) => { e.dataTransfer.setData("text/plain", id); e.dataTransfer.effectAllowed = "move"; setDragging(id); };
  const onDragEnd = () => { setDragging(null); setOver(null); };
  const allow = (e, key) => { e.preventDefault(); e.dataTransfer.dropEffect = "move"; if (over !== key) setOver(key); };
  const dropStatus = (e, status) => { e.preventDefault(); const id = e.dataTransfer.getData("text/plain") || dragging; if (id) { d.setOrderStatus(id, status); d.notify(`#${id} → ${status}`); } onDragEnd(); };
  const dropStation = (e, st) => { e.preventDefault(); const id = e.dataTransfer.getData("text/plain") || dragging; if (id && st !== "All") { d.setOrderStation(id, st); d.notify(`#${id} sent to ${st}`); } onDragEnd(); };

  return (
    <>
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div className="inline-flex flex-wrap gap-1 p-1 rounded-full border border-white/10 bg-white/[0.02]" role="tablist" data-testid="kds-station">
          {STATIONS.map((s) => (
            <button key={s} role="tab" aria-selected={station === s} onClick={() => setStation(s)} onDragOver={(e) => s !== "All" && allow(e, `st-${s}`)} onDragLeave={() => setOver(null)} onDrop={(e) => dropStation(e, s)}
              className={`rounded-full px-3 py-1.5 text-xs font-medium transition-colors ${station === s ? "bg-[var(--gold)] text-black" : "text-[var(--text-2)] hover:text-white"} ${over === `st-${s}` ? "ring-2 ring-[var(--gold)]" : ""}`} data-testid={`kds-station-${s.toLowerCase()}`}>{s}</button>
          ))}
        </div>
        <p className="text-xs muted">{dragging ? "Drop on a column to change status, or on a station to reassign" : "Drag cards between columns or stations · tap to advance"}</p>
      </div>
      <LayoutGroup>
        <div className="grid md:grid-cols-3 gap-4">
          {COLS.map(([s, label]) => {
            const list = d.orders.filter((o) => o.status === s && (station === "All" || o.station === station) && (d.outlet === "all" || o.outlet === d.outlet));
            const isOver = over === s;
            return (
              <motion.div layout key={s} onDragOver={(e) => allow(e, s)} onDragLeave={() => setOver(null)} onDrop={(e) => dropStatus(e, s)} className={`card p-4 min-h-[280px] transition-colors ${isOver ? "border-[var(--gold)] bg-[rgba(212,175,55,0.04)]" : ""}`} data-testid={`kds-col-${s}`}>
                <div className="flex items-center justify-between mb-3"><p className="text-xs uppercase tracking-[0.18em] font-semibold">{label}</p><span className="text-xs muted num">{list.length}</span></div>
                <div className="space-y-2">
                  <AnimatePresence initial={false}>
                    {list.map((o) => (
                      <motion.div layout layoutId={`kds-${o.id}`} key={o.id} initial={{ opacity: 0, scale: 0.95 }} animate={{ opacity: dragging === o.id ? 0.4 : 1, scale: 1 }} exit={{ opacity: 0, scale: 0.95 }} transition={{ type: "spring", stiffness: 320, damping: 30 }}
                        draggable onDragStart={(e) => onDragStart(e, o.id)} onDragEnd={onDragEnd} onClick={() => s !== "ready" && d.advanceOrder(o.id)} role="button" tabIndex={0}
                        className={`card-2 p-3 cursor-grab active:cursor-grabbing hover:border-[var(--line-gold)] transition-colors select-none ${s === "ready" ? "cursor-default" : ""}`} data-testid={`kds-card-${o.id}`}>
                        <div className="flex justify-between text-xs"><span className="text-[var(--gold-2)]">{o.channel}</span><span className="muted flex items-center gap-1">{o.time}<GripVertical size={12} className="opacity-50" /></span></div>
                        <p className="text-sm font-semibold num mt-1">#{o.id} <span className="muted font-normal">· {o.station}</span></p>
                        <ul className="mt-1 text-xs text-[var(--text-2)]">{o.items.map(([n, q]) => <li key={n}>{q}× {n}</li>)}</ul>
                      </motion.div>
                    ))}
                  </AnimatePresence>
                  {isOver && <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 56 }} className="rounded-xl border border-dashed border-[var(--gold)]/60 grid place-items-center text-[11px] text-[var(--gold-2)]">Drop to mark {label.toLowerCase()}</motion.div>}
                </div>
              </motion.div>
            );
          })}
        </div>
      </LayoutGroup>
    </>
  );
};
