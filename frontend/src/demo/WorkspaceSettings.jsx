import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Check, LogOut, Pencil, Trash2, UserPlus } from "lucide-react";
import { useDemo } from "./DemoContext";
import { Panel, Pill, Seg, Table } from "./ui";
import { api, apiError } from "@/lib/api";
import { useAuth } from "@/auth/AuthContext";
import { fmtDate, fmtDateTime } from "@/lib/time";
import { Activity, Credits, Modes, Profile } from "./SettingsExtra";

// Signed-in Settings: account (password, sessions), team (invites, roles) and outlets.

const ROLE_HELP = [
  ["Owner", "Everything, including the team, billing and deleting customers"],
  ["Manager", "Customers, POS imports, outlets and campaigns"],
  ["Staff", "Add customers and record visits at the counter"],
];
const cap = (s) => s[0].toUpperCase() + s.slice(1);

export const WorkspaceSettings = () => {
  const d = useDemo();
  const manager = ["owner", "manager"].includes(d.user.role);
  const tabs = [["account", "Account"], ...(manager ? [["profile", "Profile"], ["modes", "Modes & guardrails"], ["credits", "Credits"],
    ["team", "Team"], ["outlets", "Outlets"], ["activity", "Activity log"]] : [])];
  const tab = tabs.some(([t]) => t === d.tab) ? d.tab : "account";
  return (
    <div className="space-y-6" data-testid="workspace-settings">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Settings</h1><p className="text-sm muted mt-1">Your account{manager ? ", how Cinex360 works for you, team and outlets" : ""}.</p></div>
        {tabs.length > 1 && <Seg options={tabs} value={tab} onChange={d.setTab} testId="settings-tab" />}
      </div>
      {tab === "account" && <Account />}
      {tab === "team" && <Team />}
      {tab === "outlets" && <Outlets />}
      {tab === "profile" && <Profile />}
      {tab === "modes" && <Modes />}
      {tab === "credits" && <Credits />}
      {tab === "activity" && <Activity />}
    </div>
  );
};

// --- Account -------------------------------------------------------------------

const Account = () => {
  const d = useDemo();
  const { setUser, logoutAll } = useAuth();
  const nav = useNavigate();
  const u = d.user;
  const [f, setF] = useState({ current_password: "", new_password: "", confirm: "" });
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e.target.value }));

  const change = async (e) => {
    e.preventDefault();
    if (f.new_password.length < 8) { setMsg({ ok: false, text: "New password must be at least 8 characters." }); return; }
    if (f.new_password !== f.confirm) { setMsg({ ok: false, text: "The new passwords don't match." }); return; }
    setBusy(true); setMsg(null);
    try {
      const r = await api.post("/auth/change-password", { current_password: f.current_password, new_password: f.new_password });
      setUser(r.data);
      setF({ current_password: "", new_password: "", confirm: "" });
      setMsg({ ok: true, text: "Password changed. Other devices have been signed out." });
    } catch (ex) { setMsg({ ok: false, text: apiError(ex) }); }
    finally { setBusy(false); }
  };

  const signOutEverywhere = async () => {
    if (!window.confirm("Sign out on every device, including this one?")) return;
    await logoutAll();
    nav("/login", { replace: true, state: { notice: "Signed out on every device." } });
  };

  return (
    <div className="grid lg:grid-cols-2 gap-4">
      <Panel title="Your account">
        <ul className="text-sm space-y-3">
          {[["Name", u.full_name], ["Email", u.email], ["Email confirmed", u.email_verified ? "Yes" : "Not yet"], ["Role", cap(u.role)], ["Business", u.business.name], ["Currency", "SGD"], ["Timezone", "Asia/Singapore"]].map(([k, v]) => (
            <li key={k} className="flex justify-between gap-4 border-b border-white/[0.06] pb-2"><span className="muted">{k}</span><span className="text-right">{v}</span></li>
          ))}
        </ul>
        <button className="btn-ghost btn-sm mt-5" onClick={signOutEverywhere} data-testid="logout-all-btn"><LogOut size={13} /> Sign out on all devices</button>
      </Panel>
      <Panel title="Change password" sub="Other devices are signed out when you change it">
        <form onSubmit={change} className="space-y-3" data-testid="change-password-form">
          <input className="input" type="password" placeholder="Current password" autoComplete="current-password" required value={f.current_password} onChange={set("current_password")} data-testid="cp-current" />
          <input className="input" type="password" placeholder="New password (at least 8 characters)" autoComplete="new-password" required value={f.new_password} onChange={set("new_password")} data-testid="cp-new" />
          <input className="input" type="password" placeholder="Type the new password again" autoComplete="new-password" required value={f.confirm} onChange={set("confirm")} data-testid="cp-confirm" />
          {msg && <p className={`text-xs ${msg.ok ? "text-[var(--ok)]" : "text-[var(--err)]"}`} role="status" data-testid="cp-message">{msg.text}</p>}
          <button className="btn-gold btn-sm" disabled={busy} data-testid="cp-submit">{busy ? "Saving…" : "Change password"}</button>
        </form>
      </Panel>
    </div>
  );
};

// --- Team ----------------------------------------------------------------------

const Team = () => {
  const d = useDemo();
  const owner = d.user.role === "owner";
  const [team, setTeam] = useState(null);
  const [invite, setInvite] = useState({ email: "", role: "staff" });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const load = useCallback(() => {
    api.get("/team").then((r) => setTeam(r.data)).catch((ex) => setErr(apiError(ex)));
  }, []);
  useEffect(load, [load]);

  const run = async (fn, okMsg) => {
    setErr("");
    try {
      const r = await fn();
      setTeam(r.data);
      if (okMsg) d.notify(okMsg);
      return true;
    } catch (ex) { setErr(apiError(ex)); return false; }
  };

  const send = async (e) => {
    e.preventDefault();
    setBusy(true);
    if (await run(() => api.post("/team/invitations", invite), `Invitation sent to ${invite.email}`)) setInvite({ email: "", role: "staff" });
    setBusy(false);
  };

  return (
    <div className="grid lg:grid-cols-[1.5fr_1fr] gap-4">
      <div className="space-y-4">
        <Panel title="Team" sub="People who can sign in to this business">
          {err && <p className="text-sm text-[var(--err)] mb-3" role="alert" data-testid="team-error">{err}</p>}
          {!team ? <p className="text-sm muted">Loading…</p> : (
            <Table testId="team-table" cols={["Name", "Email", "Role", "Last login", ""]}
              rows={team.members.map((m) => ({ cells: [
                <span className="text-white font-medium">{m.full_name}{m.is_you && <span className="muted font-normal"> (you)</span>}</span>,
                <span className="text-xs text-[var(--text-2)]">{m.email}</span>,
                owner && !m.is_you ? (
                  <select className="input h-8 w-auto text-xs appearance-none pr-6" value={m.role} onChange={(e) => run(() => api.patch(`/team/members/${m.id}`, { role: e.target.value }), `${m.full_name} is now ${e.target.value}`)} data-testid={`role-select-${m.email}`}>
                    {["owner", "manager", "staff"].map((r) => <option key={r} value={r} className="bg-[#111]">{cap(r)}</option>)}
                  </select>
                ) : <Pill tone={m.role === "owner" ? "gold" : "muted"}>{m.role}</Pill>,
                m.last_login_at ? fmtDateTime(m.last_login_at, { year: undefined }) : "Never",
                owner && !m.is_you ? <button className="text-xs text-[var(--err)] hover:underline inline-flex items-center gap-1" onClick={() => window.confirm(`Remove ${m.full_name}? They'll be signed out and lose access straight away.`) && run(() => api.delete(`/team/members/${m.id}`), `${m.full_name} removed`)} data-testid={`remove-${m.email}`}><Trash2 size={12} /> Remove</button> : null,
              ] }))} />
          )}
        </Panel>
        {team && team.invitations.length > 0 && (
          <Panel title="Pending invitations">
            <ul className="space-y-2 text-sm" data-testid="pending-invites">
              {team.invitations.map((i) => (
                <li key={i.id} className="card-2 px-4 py-3 flex items-center justify-between gap-3">
                  <span className="min-w-0"><span className="block truncate">{i.email}</span><span className="text-xs muted">{cap(i.role)} · expires {fmtDate(i.expires_at)}</span></span>
                  {owner && <button className="text-xs text-[var(--err)] hover:underline shrink-0" onClick={() => run(() => api.delete(`/team/invitations/${i.id}`), "Invitation cancelled")} data-testid={`revoke-${i.email}`}>Cancel</button>}
                </li>
              ))}
            </ul>
          </Panel>
        )}
      </div>
      <div className="space-y-4">
        {owner && (
          <Panel title="Invite someone" sub="They get an email with a link to join">
            <form onSubmit={send} className="space-y-3" data-testid="invite-form">
              <input className="input" type="email" placeholder="Their email" required value={invite.email} onChange={(e) => setInvite((x) => ({ ...x, email: e.target.value }))} data-testid="invite-email" />
              <select className="input appearance-none" value={invite.role} onChange={(e) => setInvite((x) => ({ ...x, role: e.target.value }))} data-testid="invite-role">
                <option value="staff" className="bg-[#111]">Staff</option>
                <option value="manager" className="bg-[#111]">Manager</option>
              </select>
              {!d.user.email_verified && <p className="text-xs text-[var(--warn)]">Confirm your own email address first.</p>}
              <button className="btn-gold btn-sm" disabled={busy || !d.user.email_verified} data-testid="invite-send"><UserPlus size={13} /> {busy ? "Sending…" : "Send invitation"}</button>
            </form>
          </Panel>
        )}
        <Panel title="Roles">
          <ul className="space-y-3 text-sm">{ROLE_HELP.map(([r, t]) => <li key={r}><p className="font-semibold">{r}</p><p className="text-xs muted mt-0.5">{t}</p></li>)}</ul>
        </Panel>
      </div>
    </div>
  );
};

// --- Outlets -------------------------------------------------------------------

const Outlets = () => {
  const d = useDemo();
  const [outlets, setOutlets] = useState(null);
  const [form, setForm] = useState({ name: "", address: "" });
  const [editing, setEditing] = useState(null); // { id, name, address }
  const [err, setErr] = useState("");

  const load = useCallback(() => {
    api.get("/outlets", { params: { include_archived: true } }).then((r) => setOutlets(r.data)).catch((ex) => setErr(apiError(ex)));
  }, []);
  useEffect(load, [load]);

  const save = async (fn, okMsg) => {
    setErr("");
    try { await fn(); d.notify(okMsg); load(); return true; } catch (ex) { setErr(apiError(ex)); return false; }
  };

  const add = async (e) => {
    e.preventDefault();
    if (await save(() => api.post("/outlets", form), `${form.name} added`)) setForm({ name: "", address: "" });
  };

  return (
    <div className="grid lg:grid-cols-[1.5fr_1fr] gap-4">
      <Panel title="Outlets" sub="Visits and imports are recorded per outlet">
        {err && <p className="text-sm text-[var(--err)] mb-3" role="alert" data-testid="outlet-error">{err}</p>}
        {!outlets ? <p className="text-sm muted">Loading…</p> : (
          <ul className="space-y-2 text-sm" data-testid="outlet-list">
            {outlets.map((o) => (
              <li key={o.id} className={`card-2 px-4 py-3 ${o.archived ? "opacity-60" : ""}`}>
                {editing?.id === o.id ? (
                  <form className="space-y-2" onSubmit={async (e) => { e.preventDefault(); if (await save(() => api.patch(`/outlets/${o.id}`, { name: editing.name, address: editing.address }), "Outlet updated")) setEditing(null); }}>
                    <input className="input h-9 text-sm" value={editing.name} required onChange={(e) => setEditing({ ...editing, name: e.target.value })} data-testid="outlet-edit-name" />
                    <input className="input h-9 text-sm" placeholder="Address (optional)" value={editing.address} onChange={(e) => setEditing({ ...editing, address: e.target.value })} />
                    <div className="flex gap-2"><button className="btn-gold btn-sm" data-testid="outlet-edit-save"><Check size={13} /> Save</button><button type="button" className="btn-ghost btn-sm" onClick={() => setEditing(null)}>Cancel</button></div>
                  </form>
                ) : (
                  <div className="flex items-center justify-between gap-3">
                    <span className="min-w-0"><span className="block font-medium truncate">{o.name}</span>{o.address && <span className="text-xs muted">{o.address}</span>}</span>
                    <span className="flex items-center gap-3 shrink-0">
                      <Pill tone={o.archived ? "muted" : "ok"}>{o.archived ? "Archived" : "Active"}</Pill>
                      {!o.archived && <button className="text-xs muted hover:text-white" onClick={() => setEditing({ id: o.id, name: o.name, address: o.address || "" })} aria-label={`Rename ${o.name}`} data-testid={`outlet-edit-${o.name}`}><Pencil size={13} /></button>}
                      <button className="text-xs text-[var(--gold)] hover:underline" onClick={() => save(() => api.patch(`/outlets/${o.id}`, { archived: !o.archived }), o.archived ? `${o.name} restored` : `${o.name} archived`)} data-testid={`outlet-archive-${o.name}`}>{o.archived ? "Restore" : "Archive"}</button>
                    </span>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
        <p className="text-xs muted mt-4">Archived outlets keep their history but can't receive new visits or imports.</p>
      </Panel>
      <Panel title="Add an outlet">
        <form onSubmit={add} className="space-y-3" data-testid="outlet-add-form">
          <input className="input" placeholder="Outlet name, e.g. Tampines" required value={form.name} onChange={(e) => setForm((x) => ({ ...x, name: e.target.value }))} data-testid="outlet-add-name" />
          <input className="input" placeholder="Address (optional)" value={form.address} onChange={(e) => setForm((x) => ({ ...x, address: e.target.value }))} />
          <button className="btn-gold btn-sm" data-testid="outlet-add-btn">Add outlet</button>
        </form>
      </Panel>
    </div>
  );
};
