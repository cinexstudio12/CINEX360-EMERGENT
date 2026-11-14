import { X } from "lucide-react";
import { AnimatePresence, motion } from "framer-motion";
import { fmt } from "@/services";

export const Panel = ({ title, sub, right, children, className = "", testId }) => (
  <section className={`card p-5 sm:p-6 ${className}`} data-testid={testId}>
    {(title || right) && (
      <header className="flex items-start justify-between gap-4 mb-5">
        <div>{title && <h3 className="text-sm font-semibold">{title}</h3>}{sub && <p className="text-xs muted mt-0.5">{sub}</p>}</div>
        {right}
      </header>
    )}
    {children}
  </section>
);

export const Kpi = ({ label, value, delta, testId }) => (
  <div className="card p-4 sm:p-5" data-testid={testId}>
    <p className="text-xs muted">{label}</p>
    <p className="mt-2 text-xl sm:text-2xl font-extrabold tracking-tight num">{value}</p>
    {delta !== undefined && <p className={`mt-1 text-[11px] num ${delta >= 0 ? "text-[var(--ok)]" : "text-[var(--err)]"}`}>{fmt.delta(delta)} vs prev.</p>}
  </div>
);

export const Pill = ({ children, tone = "muted", className = "" }) => {
  const tones = {
    muted: "border-white/10 text-[var(--text-2)]", gold: "border-[var(--line-gold)] text-[var(--gold-2)]",
    ok: "border-[rgba(111,207,151,0.35)] text-[var(--ok)]", warn: "border-[rgba(242,184,75,0.35)] text-[var(--warn)]", err: "border-[rgba(235,111,111,0.35)] text-[var(--err)]",
  };
  return <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider whitespace-nowrap ${tones[tone]} ${className}`}>{children}</span>;
};

export const statusTone = (s) => {
  const k = String(s).toLowerCase();
  if (/new|live|out|lost|negative|no-show|cancel|occupied/.test(k)) return k.includes("new") || k.includes("live") ? "gold" : "err";
  if (/prepar|low|waste|at risk|neutral|reserved|billing|scheduled|arrived/.test(k)) return "warn";
  if (/ready|complete|ok|positive|available|seated|confirmed|published|vip|regular|high/.test(k)) return "ok";
  return "muted";
};

export const DemoTag = ({ children = "Demo data" }) => <span className="tag-demo">{children}</span>;

export const Seg = ({ options, value, onChange, testId, size = "sm" }) => (
  <div className="inline-flex flex-wrap gap-1 p-1 rounded-full border border-white/10 bg-white/[0.02]" role="tablist" data-testid={testId}>
    {options.map((o) => {
      const [val, label] = Array.isArray(o) ? o : [o, o];
      const on = val === value;
      return <button key={val} role="tab" aria-selected={on} onClick={() => onChange(val)} className={`rounded-full ${size === "sm" ? "px-3 py-1.5 text-xs" : "px-4 py-2 text-sm"} font-medium transition-colors ${on ? "bg-[var(--gold)] text-black" : "text-[var(--text-2)] hover:text-white"}`} data-testid={`${testId}-${String(val).toLowerCase().replace(/\s/g, "-")}`}>{label}</button>;
    })}
  </div>
);

export const Modal = ({ open, onClose, title, children, wide, testId }) => (
  <AnimatePresence>
    {open && (
      <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="fixed inset-0 z-[90] flex items-end sm:items-center justify-center sm:p-6" role="dialog" aria-modal="true" data-testid={testId}>
        <button className="absolute inset-0 bg-black/70 backdrop-blur-sm" onClick={onClose} aria-label="Close" />
        <motion.div initial={{ y: 24, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: 24, opacity: 0 }} transition={{ duration: 0.25 }} className={`relative w-full ${wide ? "sm:max-w-2xl" : "sm:max-w-md"} card-2 p-6 sm:p-7 rounded-b-none sm:rounded-2xl max-h-[90vh] overflow-y-auto`}>
          <div className="flex items-start justify-between gap-4 mb-5"><h3 className="text-lg font-bold">{title}</h3><button onClick={onClose} className="p-1.5 rounded-full hover:bg-white/5" aria-label="Close" data-testid={`${testId}-close`}><X size={18} /></button></div>
          {children}
        </motion.div>
      </motion.div>
    )}
  </AnimatePresence>
);

export const Table = ({ cols, rows, onRow, testId, mobileCard }) => (
  <>
    <div className="hidden md:block overflow-x-auto -mx-6 px-6" data-testid={testId}>
      <table className="w-full text-sm">
        <thead><tr className="text-left text-[11px] uppercase tracking-wider muted">{cols.map((c) => <th key={c} className="py-2 pr-4 font-medium">{c}</th>)}</tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} onClick={onRow ? () => onRow(r.raw ?? r) : undefined} className={`border-t border-white/[0.06] row-hover ${onRow ? "cursor-pointer" : ""}`} data-testid={`${testId}-row-${i}`}>
              {r.cells.map((c, j) => <td key={j} className="py-3 pr-4 align-middle num">{c}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
    <div className="md:hidden space-y-2">
      {rows.map((r, i) => {
        // Only clickable rows are buttons, so rows with their own controls (selects, links) stay valid HTML
        const Row = onRow ? "button" : "div";
        return (
          <Row key={i} onClick={onRow ? () => onRow(r.raw ?? r) : undefined} className="block w-full text-left card-2 p-4 text-sm">
            {mobileCard ? mobileCard(r) : <div className="grid grid-cols-2 gap-x-3 gap-y-1.5">{r.cells.slice(0, 6).map((c, j) => <div key={j}><p className="text-[10px] uppercase tracking-wider muted">{cols[j]}</p><div className="num">{c}</div></div>)}</div>}
          </Row>
        );
      })}
    </div>
  </>
);

export const Insight = ({ text, action, onAction, testId }) => (
  <div className="rounded-xl border border-[var(--line-gold)] bg-[rgba(212,175,55,0.04)] p-4 flex flex-col sm:flex-row sm:items-center gap-4" data-testid={testId}>
    <div className="flex-1"><p className="text-[10px] uppercase tracking-[0.18em] text-[var(--gold)] font-semibold">Cinex360 Insight</p><p className="mt-1.5 text-sm leading-relaxed">{text}</p></div>
    {action && <button className="btn-gold btn-sm shrink-0" onClick={onAction}>{action}</button>}
  </div>
);

export const Empty = ({ text }) => <div className="py-12 text-center text-sm muted">{text}</div>;
