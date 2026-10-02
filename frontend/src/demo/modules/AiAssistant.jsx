import { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Send, Sparkles, X } from "lucide-react";
import { useDemo } from "../DemoContext";
import { aiService } from "@/services";

export const AiAssistant = ({ embedded }) => {
  const d = useDemo();
  return (
    <AnimatePresence>
      {d.aiOpen && (
        <motion.div initial={{ opacity: 0, x: 40 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 40 }} transition={{ duration: 0.25 }} className={`${embedded ? "absolute" : "fixed"} inset-y-0 right-0 z-[60] w-full sm:w-[420px] bg-[var(--bg-1)] border-l border-white/[0.08] flex flex-col shadow-[-30px_0_80px_rgba(0,0,0,0.6)]`} data-testid="ai-drawer">
          <div className="flex items-center justify-between px-5 h-16 border-b border-white/[0.06]">
            <p className="font-semibold flex items-center gap-2"><Sparkles size={16} className="text-[var(--gold)]" /> Cinex AI</p>
            <button onClick={() => d.setAiOpen(false)} className="p-1.5 rounded-full hover:bg-white/5" aria-label="Close" data-testid="ai-drawer-close"><X size={18} /></button>
          </div>
          <div className="flex-1 overflow-y-auto p-5"><AiChat compact /></div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};

export const AiChat = ({ compact = false }) => {
  const d = useDemo();
  const [msgs, setMsgs] = useState([]);
  const [q, setQ] = useState("");
  const [thinking, setThinking] = useState(false);

  const ask = (text) => {
    if (!text.trim()) return;
    setMsgs((m) => [...m, { role: "user", text }]);
    setQ(""); setThinking(true);
    setTimeout(() => { setMsgs((m) => [...m, { role: "ai", ...aiService.answer(text) }]); setThinking(false); }, 900);
  };

  return (
    <div className="flex flex-col gap-4" data-testid="ai-chat">
      {msgs.length === 0 && (
        <div>
          <p className="text-sm text-[var(--text-2)] leading-relaxed">Ask anything about Sora Kitchen. Answers are simulated from the demo data.</p>
          <div className={`mt-4 grid gap-2 ${compact ? "" : "sm:grid-cols-2"}`}>
            {aiService.suggestions().map((s) => <button key={s} onClick={() => ask(s)} className="text-left text-sm rounded-xl border border-white/10 px-4 py-3 hover:border-[var(--line-gold)] transition-colors" data-testid="ai-suggestion">{s}</button>)}
          </div>
        </div>
      )}
      {msgs.map((m, i) => (
        <motion.div key={i} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className={m.role === "user" ? "self-end max-w-[85%] rounded-2xl rounded-br-md bg-white text-black text-sm px-4 py-2.5" : "max-w-[95%] card-2 p-4 text-sm"} data-testid={`ai-msg-${m.role}`}>
          {m.role === "user" ? m.text : (
            <>
              <p className="leading-relaxed">{m.text}</p>
              {m.actions && <div className="mt-4"><p className="text-[10px] uppercase tracking-[0.16em] text-[var(--gold)] font-semibold">Recommended actions</p><ul className="mt-2 space-y-1.5">{m.actions.map((a) => <li key={a} className="flex gap-2 text-[var(--text-2)]"><span className="text-[var(--gold)]">•</span>{a}</li>)}</ul></div>}
              {m.buttons && <div className="mt-4 flex flex-wrap gap-2">{m.buttons.map(([l, target]) => <button key={l} onClick={() => d.go(target)} className="btn-ghost btn-sm" data-testid={`ai-action-${target}`}>{l}</button>)}</div>}
            </>
          )}
        </motion.div>
      ))}
      {thinking && <div className="card-2 p-4 text-sm muted flex gap-1.5" data-testid="ai-thinking"><span className="pulse-dot">●</span><span className="pulse-dot [animation-delay:200ms]">●</span><span className="pulse-dot [animation-delay:400ms]">●</span></div>}
      <form onSubmit={(e) => { e.preventDefault(); ask(q); }} className="flex gap-2 mt-2">
        <input className="input" placeholder="Ask Cinex AI…" value={q} onChange={(e) => setQ(e.target.value)} data-testid="ai-input" />
        <button className="btn-gold h-11 w-11 shrink-0 rounded-xl" aria-label="Send" data-testid="ai-send-btn"><Send size={16} /></button>
      </form>
      {msgs.length > 0 && <div className="flex flex-wrap gap-1.5">{aiService.suggestions().slice(0, 3).map((s) => <button key={s} onClick={() => ask(s)} className="text-[11px] rounded-full border border-white/10 px-3 py-1 text-[var(--text-3)] hover:text-white">{s}</button>)}</div>}
    </div>
  );
};
