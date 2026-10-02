import { useState } from "react";
import { Sparkles } from "lucide-react";
import { useDemo } from "../DemoContext";
import { Kpi, Modal, Panel, Pill, Seg, DemoTag, Table, statusTone } from "../ui";
import { marketingService, whatsappService, fmt } from "@/services";

export default function MarketingModule() {
  const d = useDemo();
  const k = marketingService.kpis();
  const [list, setList] = useState(marketingService.campaigns());
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ audience: "inactive", offer: marketingService.offers()[0], channel: "WhatsApp" });
  const [msg, setMsg] = useState("");
  const [gen, setGen] = useState(false);
  const aud = marketingService.audiences().find((a) => a.id === f.audience);

  const generate = () => { setGen(true); setTimeout(() => { setMsg(marketingService.generateMessage(f)); setGen(false); }, 800); };
  const launch = async () => {
    await whatsappService.send(f);
    setList((l) => [{ id: `cp${l.length + 1}`, name: f.offer, audience: aud.label, channel: f.channel, sent: aud.size, orders: 0, revenue: 0, status: "Live" }, ...l]);
    setOpen(false); setMsg(""); d.notify(`Campaign launched to ${aud.size} customers (simulation)`);
  };

  return (
    <div className="space-y-6" data-testid="marketing-module">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Marketing</h1><p className="text-sm muted mt-1">Turn customer data into your next sale.</p></div>
        <div className="flex gap-2"><button className="btn-ghost btn-sm" onClick={() => { setOpen(true); setTimeout(generate, 100); }} data-testid="marketing-use-ai-btn"><Sparkles size={14} /> Use AI</button><button className="btn-gold btn-sm" onClick={() => setOpen(true)} data-testid="marketing-create-btn">Create Campaign</button></div>
      </div>
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        <Kpi label="Campaign Revenue" value={fmt.money(k.revenue)} delta={14.2} testId="mkt-kpi-rev" /><Kpi label="Customers Reached" value={fmt.int(k.reached)} delta={8.7} testId="mkt-kpi-reached" /><Kpi label="Conversion Rate" value={`${k.conversion}%`} delta={1.1} testId="mkt-kpi-conv" /><Kpi label="Repeat Revenue" value={fmt.money(k.repeatRevenue)} delta={9.4} testId="mkt-kpi-repeat" /><Kpi label="Marketing ROI" value={`${k.roi}x`} delta={6.3} testId="mkt-kpi-roi" />
      </div>
      <div className="grid lg:grid-cols-[1.5fr_1fr] gap-4">
        <Panel title="Campaigns" sub="Which campaigns generated revenue?" right={<DemoTag />}>
          <Table testId="campaigns-table" cols={["Campaign", "Audience", "Channel", "Sent", "Orders", "Revenue", "Status"]} rows={list.map((c) => ({ cells: [<span className="text-white font-medium">{c.name}</span>, c.audience, c.channel, fmt.int(c.sent), c.orders, fmt.money(c.revenue), <Pill tone={statusTone(c.status)}>{c.status}</Pill>] }))} />
        </Panel>
        <Panel title="Audiences" sub="Ready-made segments">
          <ul className="divide-y divide-white/[0.06]">{marketingService.audiences().map((a) => <li key={a.id} className="py-3 flex items-center justify-between text-sm"><div><p>{a.label}</p><p className="text-xs muted num">{a.size} customers · est. {fmt.money(a.potential)}</p></div><button className="btn-ghost btn-sm" onClick={() => { setF({ ...f, audience: a.id }); setOpen(true); }} data-testid={`audience-target-${a.id}`}>Target</button></li>)}</ul>
        </Panel>
      </div>

      <Modal open={open} onClose={() => setOpen(false)} title="Create campaign" wide testId="campaign-modal">
        <div className="grid sm:grid-cols-2 gap-5 text-sm">
          <div className="space-y-4">
            <label className="block text-xs muted">Audience<select className="input mt-1 appearance-none" value={f.audience} onChange={(e) => setF({ ...f, audience: e.target.value })} data-testid="campaign-audience-select">{marketingService.audiences().map((a) => <option key={a.id} value={a.id} className="bg-[#111]">{`${a.label} (${a.size})`}</option>)}</select></label>
            <label className="block text-xs muted">Offer<select className="input mt-1 appearance-none" value={f.offer} onChange={(e) => setF({ ...f, offer: e.target.value })} data-testid="campaign-offer-select">{marketingService.offers().map((o) => <option key={o} value={o} className="bg-[#111]">{o}</option>)}</select></label>
            <div><p className="text-xs muted mb-1">Channel</p><Seg options={marketingService.channels().map((c) => [c, c === "SMS" || c === "Push" ? `${c} (soon)` : c])} value={f.channel} onChange={(c) => (c === "SMS" || c === "Push" ? d.notify(`${c} channel is a placeholder in this demo`) : setF({ ...f, channel: c }))} testId="campaign-channel" /></div>
            <div className="card-2 p-3 text-xs"><p className="muted">Estimated reach</p><p className="font-bold num text-base mt-0.5">{aud.size} customers</p><p className="muted mt-1">Potential revenue <span className="text-white num">{fmt.money(aud.potential)}</span> · simulated</p></div>
          </div>
          <div className="flex flex-col">
            <div className="flex items-center justify-between mb-1"><p className="text-xs muted">Message</p><button className="text-xs text-[var(--gold)] flex items-center gap-1" onClick={generate} data-testid="campaign-generate-btn"><Sparkles size={12} /> {gen ? "Generating…" : "Generate with Cinex AI"}</button></div>
            <textarea className="input flex-1 min-h-[200px] py-3 resize-none text-sm leading-relaxed" value={msg} onChange={(e) => setMsg(e.target.value)} placeholder="Write your message or let Cinex AI draft it." data-testid="campaign-message" />
            <button className="btn-gold btn-md mt-3" onClick={launch} disabled={!msg} data-testid="campaign-launch-btn">Launch on {f.channel}</button>
            <p className="text-[11px] muted mt-2 text-center">Simulation — no messages are sent.</p>
          </div>
        </div>
      </Modal>
    </div>
  );
}
