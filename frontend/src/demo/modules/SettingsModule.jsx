import { Check } from "lucide-react";
import { useDemo } from "../DemoContext";
import { Panel, Pill, Seg, DemoTag, Table } from "../ui";
import { OUTLETS } from "@/data/demo";

// Team accounts and roles are on the roadmap (Phase 1); this shows how they will look.
const TEAM = [["Sarah Chen", "Owner", "All outlets"], ["Daniel Tan", "Manager", "Orchard"], ["Mei Ling Ong", "Staff", "Marina Bay"], ["Ravi Kumar", "Staff", "Bugis"]];
const ROLES = [["Owner", "Everything, including billing and deleting customers"], ["Manager", "Customers, imports and campaigns for their outlets"], ["Staff", "Add customers and record visits at the counter"]];

export default function SettingsModule() {
  const d = useDemo();
  const tab = d.tab && d.tab !== "__more" ? d.tab : "team";
  return (
    <div className="space-y-6" data-testid="settings-module">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Settings</h1><p className="text-sm muted mt-1">Team, outlets and account.</p></div>
        <Seg options={[["team", "Team"], ["outlets", "Outlets"], ["account", "Account"]]} value={tab} onChange={d.setTab} testId="settings-tab" />
      </div>
      {tab === "team" && <div className="grid lg:grid-cols-[1.4fr_1fr] gap-4">
        <Panel title="Team" sub="Who can sign in" right={<DemoTag />}><Table testId="team-table" cols={["Name", "Role", "Outlet"]} rows={TEAM.map(([n, r, o]) => ({ cells: [<span className="text-white font-medium">{n}</span>, <Pill tone={r === "Owner" ? "gold" : "muted"}>{r}</Pill>, o] }))} /></Panel>
        <Panel title="Roles" sub="What each role can do"><ul className="space-y-3 text-sm">{ROLES.map(([r, t]) => <li key={r}><p className="font-semibold">{r}</p><p className="text-xs muted mt-0.5">{t}</p></li>)}</ul></Panel>
      </div>}
      {tab === "outlets" && <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">{OUTLETS.filter((o) => o.id !== "all").map((o) => <Panel key={o.id} title={o.name} sub="Singapore" right={<Pill tone="ok">Active</Pill>}><p className="text-xs text-[var(--text-2)]">Share of revenue <span className="text-white num">{Math.round(o.share * 100)}%</span></p><button className="btn-ghost btn-sm mt-4" onClick={() => { d.setOutlet(o.id); d.go("home"); }} data-testid={`outlet-open-${o.id}`}>View dashboard</button></Panel>)}</div>}
      {tab === "account" && <Panel title="Account" sub={`${d.business} · Early access`}><ul className="text-sm space-y-3">{[["Owner", d.ownerFull], ["Plan", "Early access (pricing coming soon)"], ["Currency", "SGD"], ["Timezone", "Asia/Singapore"], ["Data", "Demo dataset · resets on reload"]].map(([k, v]) => <li key={k} className="flex justify-between border-b border-white/[0.06] pb-2"><span className="muted">{k}</span><span>{v}</span></li>)}</ul><p className="mt-4 text-xs text-[var(--ok)] flex items-center gap-1.5"><Check size={12} /> All simulated data is stored in your browser session only.</p></Panel>}
    </div>
  );
}
