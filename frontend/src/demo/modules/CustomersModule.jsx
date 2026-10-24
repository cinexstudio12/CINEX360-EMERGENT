import { useState } from "react";
import { useDemo } from "../DemoContext";
import { Kpi, Modal, Panel, Pill, Seg, DemoTag, Table, statusTone } from "../ui";
import { customerService, fmt } from "@/services";
import { LiveCrm } from "./CustomersLive";

export default function CustomersModule() {
  const d = useDemo();
  const tab = d.tab || "crm";
  return (
    <div className="space-y-6" data-testid="customers-module">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">{tab === "loyalty" ? "Loyalty" : "Customers"}</h1><p className="text-sm muted mt-1">Know who your best customers are.</p></div>
        <div className="flex items-center gap-3">
          {!d.workspace && <Seg options={[["crm", "CRM"], ["loyalty", "Loyalty"]]} value={tab} onChange={d.setTab} testId="customers-tab" />}
        </div>
      </div>
      {d.workspace ? <LiveCrm /> : tab === "crm" ? <Crm /> : <Loyalty />}
    </div>
  );
}

const Crm = () => {
  const d = useDemo();
  const [seg, setSeg] = useState("All");
  const [sel, setSel] = useState(null);
  const list = customerService.list(d.outlet).filter((c) => seg === "All" || c.segment === seg);
  return (
    <>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Kpi label="Customers" value="4,812" delta={6.2} testId="crm-kpi-total" /><Kpi label="Returning rate" value="41%" delta={3} testId="crm-kpi-returning" /><Kpi label="Avg lifetime spend" value={fmt.money(286)} delta={4.8} testId="crm-kpi-ltv" /><Kpi label="At risk (30d+)" value="126" delta={-8.1} testId="crm-kpi-risk" />
      </div>
      <div className="flex items-center justify-between gap-3 flex-wrap"><Seg options={customerService.segments()} value={seg} onChange={setSeg} testId="crm-segment" /><DemoTag /></div>
      <Panel title="Customer database" sub="Click a customer to open their profile">
        <Table testId="crm-table" onRow={setSel} cols={["Customer", "Last visit", "Visits", "Lifetime spend", "Avg order", "Favourite", "Channel", "Points", "Segment"]}
          rows={list.map((c) => ({ raw: c, cells: [<span className="text-white font-medium">{c.name}</span>, c.lastVisit, c.visits, fmt.money(c.spend), fmt.money(c.aov), c.fav, c.channel, c.points, <Pill tone={statusTone(c.segment)}>{c.segment}</Pill>] }))}
          mobileCard={(r) => <div className="flex items-center justify-between"><div><p className="font-medium">{r.raw.name}</p><p className="text-xs muted">{r.raw.visits} visits · {fmt.money(r.raw.spend)} · {r.raw.lastVisit}</p></div><Pill tone={statusTone(r.raw.segment)}>{r.raw.segment}</Pill></div>} />
      </Panel>
      <Modal open={!!sel} onClose={() => setSel(null)} title={sel?.name} wide testId="customer-profile-modal">
        {sel && (
          <div className="grid sm:grid-cols-[1fr_1.2fr] gap-6 text-sm">
            <div className="space-y-4">
              <div className="flex items-center gap-2"><Pill tone={statusTone(sel.segment)}>{sel.segment}</Pill><span className="muted text-xs">{sel.channel} preferred</span></div>
              <div className="grid grid-cols-2 gap-2">{[["Visits", sel.visits], ["Lifetime Spend", fmt.money(sel.spend)], ["Average Order", fmt.money(sel.aov)], ["Loyalty points", sel.points], ["Favourite", sel.fav], ["Last Visit", sel.lastVisit]].map(([k, v]) => <div key={k} className="card-2 p-3"><p className="text-[10px] uppercase tracking-wider muted">{k}</p><p className="font-semibold num mt-1 text-sm">{v}</p></div>)}</div>
              <div className="text-xs text-[var(--text-2)] space-y-1"><p>{sel.phone}</p><p>{sel.email}</p><p>Last campaign: {sel.campaign}</p></div>
              <div className="flex gap-2"><button className="btn-gold btn-sm" onClick={() => d.go("marketing")} data-testid="customer-send-offer-btn">Send offer</button></div>
            </div>
            <div><p className="text-xs uppercase tracking-wider muted mb-3">Timeline</p>
              <ol className="relative border-l border-white/10 pl-5 space-y-4">{customerService.timeline().map((t, i) => <li key={i} className="relative"><span className={`absolute -left-[26px] top-1 h-3 w-3 rounded-full border-2 ${/Campaign|Reward/.test(t.type) ? "border-[var(--gold)] bg-[var(--gold)]" : "border-white/30 bg-[var(--bg-2)]"}`} /><p className="font-medium">{t.type}{t.amount && <span className="muted font-normal"> · {fmt.money(t.amount, 2)}</span>}</p><p className="text-xs text-[var(--text-3)]">{t.text}</p><p className="text-[11px] muted">{t.when}</p></li>)}</ol>
            </div>
          </div>
        )}
      </Modal>
    </>
  );
};

const Loyalty = () => {
  const d = useDemo();
  const L = customerService.loyalty();
  const [type, setType] = useState("Points");
  const [rate, setRate] = useState(1);
  const [reward, setReward] = useState(100);
  const [extras, setExtras] = useState({ "VIP tiers": true, "Birthday rewards": true, "Referral rewards": false });
  return (
    <>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3"><Kpi label="Members" value={fmt.int(L.members)} delta={9.3} testId="loy-kpi-members" /><Kpi label="Repeat visits / member" value={`${L.repeatVisits}×`} delta={4.1} testId="loy-kpi-repeat" /><Kpi label="Rewards redeemed" value={fmt.int(L.redeemed)} delta={12.6} testId="loy-kpi-redeemed" /><Kpi label="Revenue from members" value={fmt.money(L.revenue)} delta={11.2} testId="loy-kpi-rev" /></div>
      <div className="grid lg:grid-cols-2 gap-4">
        <Panel title="Loyalty builder" sub="Design how members earn and redeem" right={<DemoTag>Simulation</DemoTag>}>
          <Seg options={["Points", "Visits", "Cashback"]} value={type} onChange={setType} testId="loyalty-type" />
          <div className="mt-5 grid grid-cols-2 gap-3 text-sm">
            <label className="text-xs muted">{type === "Points" ? "Spend S$1 = points" : type === "Visits" ? "Visits for a reward" : "Cashback %"}<input type="number" className="input mt-1 num" value={rate} onChange={(e) => setRate(Number(e.target.value))} data-testid="loyalty-rate-input" /></label>
            <label className="text-xs muted">{type === "Points" ? "Points for S$5 reward" : "Reward value (S$)"}<input type="number" className="input mt-1 num" value={reward} onChange={(e) => setReward(Number(e.target.value))} data-testid="loyalty-reward-input" /></label>
          </div>
          <div className="mt-5 space-y-2">{Object.keys(extras).map((k) => <label key={k} className="flex items-center justify-between card-2 p-3 text-sm cursor-pointer"><span>{k}</span><input type="checkbox" checked={extras[k]} onChange={() => setExtras({ ...extras, [k]: !extras[k] })} className="accent-[var(--gold)] h-4 w-4" data-testid={`loyalty-extra-${k.split(" ")[0].toLowerCase()}`} /></label>)}</div>
          <button className="btn-gold btn-md mt-5 w-full" onClick={() => d.notify("Loyalty program saved (simulation)")} data-testid="loyalty-save-btn">Save program</button>
        </Panel>
        <Panel title="Preview" sub="What members see">
          <div className="rounded-2xl border border-[var(--line-gold)] p-6 bg-[radial-gradient(ellipse_at_top_left,rgba(212,175,55,0.12),transparent_60%)]">
            <p className="eyebrow">{d.business} Rewards</p>
            <p className="mt-6 text-3xl font-extrabold num">{type === "Points" ? `Spend S$1 = ${rate} point${rate === 1 ? "" : "s"}` : type === "Visits" ? `${rate} visits = reward` : `${rate}% cashback`}</p>
            <p className="mt-2 text-sm text-[var(--text-2)] num">{type === "Points" ? `${reward} points = S$5 reward` : `Reward worth ${fmt.money(reward)}`}</p>
            <div className="mt-6 flex flex-wrap gap-2">{Object.entries(extras).filter(([, v]) => v).map(([k]) => <Pill key={k} tone="gold">{k}</Pill>)}</div>
          </div>
          <p className="mt-5 text-xs text-[var(--text-2)] leading-relaxed">Members make up {L.memberShare}% of customers but {Math.round((L.revenue / 262000) * 100)}% of revenue this quarter.</p>
        </Panel>
      </div>
    </>
  );
};
