import { useState } from "react";
import { Check } from "lucide-react";
import { useDemo } from "../DemoContext";
import { Kpi, Panel, Pill, Seg, DemoTag, Table } from "../ui";
import { staffService, fmt } from "@/services";
import { OUTLETS } from "@/data/demo";

export default function SettingsModule() {
  const d = useDemo();
  const tab = d.tab && d.tab !== "__more" ? d.tab : "staff";
  const [role, setRole] = useState("Manager");
  const [perms, setPerms] = useState(staffService.rolePerms());
  const staff = staffService.list();
  const toggle = (i) => setPerms({ ...perms, [role]: perms[role].map((v, j) => (j === i ? (v ? 0 : 1) : v)) });

  return (
    <div className="space-y-6" data-testid="settings-module">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Settings</h1><p className="text-sm muted mt-1">Staff, permissions and outlets.</p></div>
        <Seg options={[["staff", "Staff"], ["permissions", "Permissions"], ["outlets", "Outlets"], ["account", "Account"]]} value={tab} onChange={d.setTab} testId="settings-tab" />
      </div>
      {tab === "staff" && <>
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3"><Kpi label="Employees" value={staff.length} /><Kpi label="On shift now" value={4} /><Kpi label="Hours this week" value={staff.reduce((s, x) => s + x.hours, 0)} /><Kpi label="Sales by cashiers" value={fmt.money(staff.reduce((s, x) => s + x.sales, 0))} /></div>
        <Panel title="Team" sub="This week" right={<DemoTag />}><Table testId="staff-table" cols={["Employee", "Role", "Outlet", "Shift", "Hours", "Sales", "Orders handled"]} rows={staff.map((s) => ({ cells: [<span className="text-white font-medium">{s.name}</span>, <Pill tone={s.role === "Manager" ? "gold" : "muted"}>{s.role}</Pill>, s.outlet, s.shift, s.hours, s.sales ? fmt.money(s.sales) : "—", s.orders || "—"] }))} /></Panel>
      </>}
      {tab === "permissions" && <Panel title="Role permissions" sub="Toggle what each role can do" right={<Seg options={Object.keys(perms)} value={role} onChange={setRole} testId="perm-role" />}>
        <ul className="divide-y divide-white/[0.06]">{staffService.permissions().map((p, i) => <li key={p} className="py-3 flex items-center justify-between text-sm"><span>{p}</span><button onClick={() => toggle(i)} className={`h-6 w-11 rounded-full p-0.5 transition-colors ${perms[role][i] ? "bg-[var(--gold)]" : "bg-white/10"}`} aria-label={p} aria-pressed={!!perms[role][i]} data-testid={`perm-toggle-${i}`}><span className={`block h-5 w-5 rounded-full bg-white transition-transform ${perms[role][i] ? "translate-x-5" : ""}`} /></button></li>)}</ul>
        <button className="btn-gold btn-sm mt-4" onClick={() => d.notify(`${role} permissions saved (simulation)`)} data-testid="perm-save-btn">Save</button>
      </Panel>}
      {tab === "outlets" && <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">{OUTLETS.filter((o) => o.id !== "all").map((o) => <Panel key={o.id} title={o.name} sub="Singapore" right={<Pill tone="ok">Active</Pill>}><p className="text-xs text-[var(--text-2)]">Share of revenue <span className="text-white num">{Math.round(o.share * 100)}%</span></p><button className="btn-ghost btn-sm mt-4" onClick={() => { d.setOutlet(o.id); d.go("home"); }} data-testid={`outlet-open-${o.id}`}>View dashboard</button></Panel>)}<Panel title="Add outlet" sub="Tampines · coming soon"><p className="text-xs muted">New outlets inherit menu, roles and loyalty automatically.</p><button className="btn-gold btn-sm mt-4" onClick={() => d.notify("Outlet creation is simulated in this demo")}>Add outlet</button></Panel></div>}
      {tab === "account" && <Panel title="Account" sub={`${d.business} · Early access`}><ul className="text-sm space-y-3">{[["Owner", d.ownerFull], ["Plan", "Early access (pricing coming soon)"], ["Currency", "SGD"], ["Timezone", "Asia/Singapore"], ["Data", "Demo dataset · resets on reload"]].map(([k, v]) => <li key={k} className="flex justify-between border-b border-white/[0.06] pb-2"><span className="muted">{k}</span><span>{v}</span></li>)}</ul><p className="mt-4 text-xs text-[var(--ok)] flex items-center gap-1.5"><Check size={12} /> All simulated data is stored in your browser session only.</p></Panel>}
    </div>
  );
}
