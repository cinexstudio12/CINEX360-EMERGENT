import { useState } from "react";
import { Modal, DemoTag } from "../ui";
import { integrationsService } from "@/services";

export default function IntegrationsModule({ standalone = false }) {
  const [sel, setSel] = useState(null);
  const cats = integrationsService.categories();
  return (
    <div className="space-y-8" data-testid="integrations-module">
      {!standalone && <div className="flex items-end justify-between gap-4 flex-wrap"><div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Integration Center</h1><p className="text-sm muted mt-1">Connect the tools you already use.</p></div><DemoTag>Integration-ready · simulated</DemoTag></div>}
      {cats.map((c) => (
        <section key={c.cat}>
          <div className="flex items-baseline justify-between mb-3"><h3 className="text-sm font-semibold">{c.cat}</h3><p className="text-xs muted hidden sm:block">{integrationsService.desc(c.cat)}</p></div>
          <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-4 gap-3">
            {c.items.map((name) => (
              <div key={name} className="card p-4 flex flex-col hover:border-white/20 transition-colors" data-testid={`integration-card-${name.replace(/\s/g, "-").toLowerCase()}`}>
                <div className="flex items-center gap-3"><span className="h-9 w-9 rounded-lg bg-white/[0.06] grid place-items-center text-xs font-bold text-[var(--text-2)]">{name.slice(0, 2).toUpperCase()}</span><p className="font-semibold text-sm leading-tight">{name}</p></div>
                <p className="mt-3 text-xs text-[var(--text-3)] flex-1 leading-relaxed">{integrationsService.desc(c.cat)}</p>
                <div className="mt-4 flex items-center justify-between gap-2"><span className="text-[10px] uppercase tracking-wider muted">Available for future integration</span><button className="btn-ghost btn-sm" onClick={() => setSel(name)} data-testid={`integration-connect-${name.replace(/\s/g, "-").toLowerCase()}`}>Connect</button></div>
              </div>
            ))}
          </div>
        </section>
      ))}
      <Modal open={!!sel} onClose={() => setSel(null)} title={`Connect ${sel}`} testId="integration-modal">
        <p className="text-sm text-[var(--text-2)] leading-relaxed">Demo integration. API connection will be available in the production version.</p>
        <p className="mt-3 text-xs muted">Cinex360 is architected with service adapters so {sel} can be connected without changing the interface you see here. No partnership or live connection is implied.</p>
        <button className="btn-gold btn-md w-full mt-6" onClick={() => setSel(null)} data-testid="integration-modal-ok">Got it</button>
      </Modal>
    </div>
  );
}
