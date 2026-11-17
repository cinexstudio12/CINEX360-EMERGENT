import { useCallback, useEffect, useState } from "react";
import { Plus, Search, Trash2, Pencil, Download } from "lucide-react";
import { useDemo } from "../DemoContext";
import { Kpi, Modal, Panel, Pill, Seg, Empty, Table, statusTone } from "../ui";
import { fmt } from "@/services";
import { api, apiError } from "@/lib/api";
import { businessLocalToIso, fmtDate, fmtDateTime, nowInBusiness } from "@/lib/time";

// Signed-in CRM: real customers from /api/customers. Logged-out visitors see the sample CRM instead.

const SEGMENTS = ["All", "New", "Regular", "VIP", "At Risk", "Lost"];
const SOURCES = [
  ["walk_in", "Walk-in"], ["qr", "QR code"], ["instagram", "Instagram"], ["facebook", "Facebook"], ["google", "Google"],
  ["whatsapp", "WhatsApp"], ["referral", "Referral"], ["delivery", "Delivery app"], ["import", "Import"], ["other", "Other"],
];
const sourceLabel = (v) => SOURCES.find(([k]) => k === v)?.[1] || "—";
const CONSENT_CHANNELS = [["whatsapp", "WhatsApp"], ["sms", "SMS"], ["email", "Email"]];
const PAGE = 50;

const ago = (iso) => {
  if (!iso) return "Never";
  const days = Math.floor((Date.now() - new Date(iso).getTime()) / 86400000);
  return days <= 0 ? "Today" : days === 1 ? "Yesterday" : `${days} days ago`;
};
const day = (iso) => (iso ? fmtDate(iso) : "—");
const phone = (p) => (p ? p.replace(/^\+65(\d{4})(\d{4})$/, "+65 $1 $2") : p);
const money = (n) => (n === null || n === undefined ? "—" : fmt.money(n, n % 1 ? 2 : 0));
const localNow = nowInBusiness;

export const LiveCrm = () => {
  const [summary, setSummary] = useState(null);
  const [seg, setSeg] = useState("All");
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState("");
  const [adding, setAdding] = useState(false);
  const [openId, setOpenId] = useState(null);

  // Debounce the search box
  useEffect(() => {
    const t = setTimeout(() => setQuery(q.trim()), 300);
    return () => clearTimeout(t);
  }, [q]);

  const load = useCallback(async (offset = 0) => {
    setLoading(true); setErr("");
    try {
      const params = { limit: PAGE, offset };
      if (seg !== "All") params.segment = seg;
      if (query) params.q = query;
      const [list, sum] = await Promise.all([
        api.get("/customers", { params }),
        offset === 0 ? api.get("/customers/summary") : Promise.resolve(null),
      ]);
      setItems((prev) => (offset === 0 ? list.data.items : [...prev, ...list.data.items]));
      setTotal(list.data.total);
      if (sum) setSummary(sum.data);
    } catch (ex) {
      setErr(apiError(ex, "Couldn't load customers."));
    } finally {
      setLoading(false);
    }
  }, [seg, query]);

  useEffect(() => { load(0); }, [load]);

  const refresh = () => load(0);

  return (
    <>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Kpi label="Customers" value={summary ? fmt.int(summary.total) : "—"} testId="crm-kpi-total" />
        <Kpi label="Returning rate" value={summary?.returning_rate != null ? `${summary.returning_rate}%` : "—"} testId="crm-kpi-returning" />
        <Kpi label="Avg lifetime spend" value={summary?.avg_lifetime_spend != null ? money(summary.avg_lifetime_spend) : "—"} testId="crm-kpi-ltv" />
        <Kpi label="At risk (30d+)" value={summary ? fmt.int(summary.at_risk) : "—"} testId="crm-kpi-risk" />
      </div>

      <div className="flex items-center justify-between gap-3 flex-wrap">
        <Seg options={SEGMENTS.map((s) => [s, s === "All" || !summary ? s : `${s} · ${summary.segments[s] ?? 0}`])} value={seg} onChange={setSeg} testId="crm-segment" />
        <div className="flex items-center gap-2 flex-1 sm:flex-none">
          <label className="relative flex-1 sm:w-64">
            <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--text-3)]" />
            <input className="input h-9 pl-9 text-xs" placeholder="Search name, phone or email" value={q} onChange={(e) => setQ(e.target.value)} data-testid="crm-search-input" />
          </label>
          <button className="btn-gold btn-sm shrink-0" onClick={() => setAdding(true)} data-testid="crm-add-btn"><Plus size={14} /> Add customer</button>
        </div>
      </div>

      <Panel title="Customer database" sub={loading && !items.length ? "Loading…" : `${fmt.int(total)} customer${total === 1 ? "" : "s"}${seg !== "All" ? ` · ${seg}` : ""}`}>
        {err && <p className="text-sm text-[var(--err)] mb-3" role="alert">{err} <button className="underline" onClick={refresh}>Retry</button></p>}
        {!loading && !err && items.length === 0 ? (
          <div className="text-center" data-testid="crm-empty">
            <Empty text={query || seg !== "All" ? "No customers match." : "No customers yet. Add your first one to start building your list."} />
            {!query && seg === "All" && <button className="btn-gold btn-sm -mt-6 mb-6" onClick={() => setAdding(true)}><Plus size={14} /> Add customer</button>}
          </div>
        ) : (
          <Table testId="crm-table" onRow={(c) => setOpenId(c.id)}
            cols={["Customer", "Contact", "Last visit", "Visits", "Lifetime spend", "Avg spend", "Source", "Segment"]}
            rows={items.map((c) => ({ raw: c, cells: [
              <span className="text-white font-medium">{c.full_name || "Unnamed"}</span>,
              <span className="text-xs text-[var(--text-2)]">{phone(c.phone) || c.email || (c.pos_customer_ref && `POS ID ${c.pos_customer_ref}`)}</span>,
              ago(c.last_visit_at), c.visit_count, money(c.total_spent), money(c.avg_spent), sourceLabel(c.acquisition_channel),
              <Pill tone={statusTone(c.segment)}>{c.segment}</Pill>,
            ] }))}
            mobileCard={(r) => <div className="flex items-center justify-between"><div><p className="font-medium">{r.raw.full_name || phone(r.raw.phone) || r.raw.email || `POS ID ${r.raw.pos_customer_ref}`}</p><p className="text-xs muted">{r.raw.visit_count} visits · {money(r.raw.total_spent)} · {ago(r.raw.last_visit_at)}</p></div><Pill tone={statusTone(r.raw.segment)}>{r.raw.segment}</Pill></div>} />
        )}
        {items.length < total && <button className="btn-ghost btn-sm mt-4" disabled={loading} onClick={() => load(items.length)} data-testid="crm-load-more">{loading ? "Loading…" : "Load more"}</button>}
      </Panel>

      <Modal open={adding} onClose={() => setAdding(false)} title="Add customer" testId="crm-add-modal">
        {adding && <CustomerForm onSaved={(c) => { setAdding(false); refresh(); setOpenId(c.id); }} />}
      </Modal>
      <CustomerProfile id={openId} onClose={() => setOpenId(null)} onChanged={refresh} />
    </>
  );
};

const CustomerForm = ({ customer, onSaved }) => {
  const editing = !!customer;
  const [form, setForm] = useState(() => ({
    full_name: customer?.full_name || "", phone: customer?.phone || "", email: customer?.email || "",
    birthday: customer?.birthday || "", acquisition_channel: customer?.acquisition_channel || "walk_in",
    tags: (customer?.tags || []).join(", "), notes: customer?.notes || "",
  }));
  const [consents, setConsents] = useState([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    // Customers imported with only a POS customer ID can be edited without adding a phone or email
    if (!form.phone.trim() && !form.email.trim() && !customer?.pos_customer_ref) { setErr("Add a phone number or an email."); return; }
    setBusy(true); setErr("");
    const body = {
      ...form,
      birthday: form.birthday || null,
      tags: form.tags.split(",").map((t) => t.trim()).filter(Boolean),
    };
    try {
      const r = editing
        ? await api.patch(`/customers/${customer.id}`, body)
        : await api.post("/customers", { ...body, consents });
      onSaved(r.data);
    } catch (ex) {
      setErr(apiError(ex));
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-3" data-testid="crm-customer-form">
      <input className="input" placeholder="Name" value={form.full_name} onChange={set("full_name")} data-testid="crm-form-name" />
      <div className="grid grid-cols-2 gap-3">
        <input className="input" placeholder="Phone (e.g. 9123 4567)" inputMode="tel" value={form.phone} onChange={set("phone")} data-testid="crm-form-phone" />
        <input className="input" type="email" placeholder="Email" value={form.email} onChange={set("email")} data-testid="crm-form-email" />
      </div>
      <div className="grid grid-cols-2 gap-3">
        <label className="text-xs muted">Birthday<input className="input mt-1" type="date" value={form.birthday} onChange={set("birthday")} data-testid="crm-form-birthday" /></label>
        <label className="text-xs muted">How they found you
          <select className="input mt-1 appearance-none" value={form.acquisition_channel} onChange={set("acquisition_channel")} data-testid="crm-form-source">
            {SOURCES.map(([v, l]) => <option key={v} value={v} className="bg-[#111]">{l}</option>)}
          </select>
        </label>
      </div>
      <input className="input" placeholder="Tags, comma separated (e.g. VIP, Office lunch)" value={form.tags} onChange={set("tags")} data-testid="crm-form-tags" />
      <textarea className="input h-20 py-3 resize-none" placeholder="Notes" value={form.notes} onChange={set("notes")} data-testid="crm-form-notes" />
      {!editing && (
        <fieldset className="card p-3">
          <legend className="text-xs muted px-1">Marketing consent</legend>
          <p className="text-[11px] muted mb-2">Tick only the channels the customer has agreed to receive offers on.</p>
          <div className="flex gap-4">
            {CONSENT_CHANNELS.map(([v, l]) => (
              <label key={v} className="flex items-center gap-2 text-sm cursor-pointer">
                <input type="checkbox" className="accent-[var(--gold)] h-4 w-4" checked={consents.includes(v)} onChange={() => setConsents((c) => (c.includes(v) ? c.filter((x) => x !== v) : [...c, v]))} data-testid={`crm-form-consent-${v}`} />{l}
              </label>
            ))}
          </div>
        </fieldset>
      )}
      {err && <p className="text-xs text-[var(--err)]" role="alert" data-testid="crm-form-error">{err}</p>}
      <button className="btn-gold btn-md mt-1" disabled={busy} data-testid="crm-form-submit">{busy ? "Saving…" : editing ? "Save changes" : "Add customer"}</button>
    </form>
  );
};

const CustomerProfile = ({ id, onClose, onChanged }) => {
  const d = useDemo();
  const [c, setC] = useState(null);
  const [err, setErr] = useState("");
  const [editing, setEditing] = useState(false);
  const [outlets, setOutlets] = useState([]);

  useEffect(() => {
    if (!id) { setC(null); setEditing(false); return; }
    setErr("");
    api.get(`/customers/${id}`).then((r) => setC(r.data)).catch((ex) => setErr(apiError(ex)));
    api.get("/outlets").then((r) => setOutlets(r.data)).catch(() => {});
  }, [id]);

  const updated = (data, msg) => { setC(data); onChanged(); if (msg) d.notify(msg); };

  const setConsent = async (channel, status) => {
    try {
      const r = await api.post(`/customers/${id}/consents`, { channel, status });
      updated(r.data, `${channel === "sms" ? "SMS" : channel[0].toUpperCase() + channel.slice(1)} consent ${status}`);
    } catch (ex) { setErr(apiError(ex)); }
  };

  // PDPA access request: everything held about this customer, as a file to send them
  const exportData = async () => {
    try {
      const r = await api.get(`/customers/${id}/export`, { responseType: "blob" });
      const name = /filename="([^"]+)"/.exec(r.headers?.["content-disposition"] || "")?.[1] || "customer-data.json";
      const url = URL.createObjectURL(r.data);
      const a = document.createElement("a");
      a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      d.notify("Customer data downloaded");
    } catch (ex) { setErr(apiError(ex)); }
  };

  // PDPA deletion request
  const remove = async () => {
    if (!window.confirm(`Erase ${c.full_name || "this customer"}? This can't be undone.

Their contact details, consent, tags, vouchers and stamps are deleted, and their details are removed from message logs, WiFi sign-ins, feedback and uploaded POS files. Visit amounts stay in your revenue totals without their name.`)) return;
    try {
      await api.delete(`/customers/${id}`);
      d.notify("Customer erased");
      onChanged(); onClose();
    } catch (ex) { setErr(apiError(ex)); }
  };

  return (
    <Modal open={!!id} onClose={onClose} title={c ? c.full_name || phone(c.phone) || c.email || `POS ID ${c.pos_customer_ref}` : "Customer"} wide testId="customer-profile-modal">
      {err && <p className="text-sm text-[var(--err)] mb-3" role="alert">{err}</p>}
      {!c ? !err && <p className="text-sm muted">Loading…</p> : editing ? (
        <CustomerForm customer={c} onSaved={(data) => { setEditing(false); updated(data, "Customer updated"); }} />
      ) : (
        <div className="grid sm:grid-cols-[1fr_1.15fr] gap-6 text-sm" data-testid="customer-profile">
          <div className="space-y-4">
            <div className="flex items-center gap-2 flex-wrap"><Pill tone={statusTone(c.segment)}>{c.segment}</Pill>{c.tags.map((t) => <Pill key={t}>{t}</Pill>)}</div>
            <div className="grid grid-cols-2 gap-2">
              {[["Visits", c.visit_count], ["Lifetime spend", money(c.total_spent)], ["Avg spend", money(c.avg_spent)], ["Last visit", ago(c.last_visit_at)], ["Customer since", day(c.created_at)], ["Birthday", c.birthday ? fmtDate(c.birthday, { year: undefined }) : "—"]].map(([k, v]) => (
                <div key={k} className="card-2 p-3"><p className="text-[10px] uppercase tracking-wider muted">{k}</p><p className="font-semibold num mt-1 text-sm">{v}</p></div>
              ))}
            </div>
            <div className="text-xs text-[var(--text-2)] space-y-1">
              {c.phone && <p>{phone(c.phone)}</p>}{c.email && <p>{c.email}</p>}{c.pos_customer_ref && <p>POS customer ID: {c.pos_customer_ref}</p>}
              <p>Found you via: {sourceLabel(c.acquisition_channel)}</p>
              {c.notes && <p className="whitespace-pre-wrap text-[var(--text-3)]">{c.notes}</p>}
            </div>
            <div>
              <p className="text-xs uppercase tracking-wider muted mb-2">Marketing consent</p>
              <ul className="space-y-1.5" data-testid="customer-consents">
                {CONSENT_CHANNELS.map(([ch, label]) => {
                  const s = c.consents[ch];
                  const granted = s?.status === "granted";
                  return (
                    <li key={ch} className="flex items-center justify-between card-2 px-3 py-2">
                      <span>{label} <span className={`text-[11px] ${granted ? "text-[var(--ok)]" : "muted"}`}>· {granted ? `opted in ${day(s.captured_at)}` : s ? `withdrawn ${day(s.captured_at)}` : "not asked"}</span></span>
                      <button className="text-xs text-[var(--gold)] hover:underline" onClick={() => setConsent(ch, granted ? "withdrawn" : "granted")} data-testid={`consent-toggle-${ch}`}>{granted ? "Withdraw" : "Opt in"}</button>
                    </li>
                  );
                })}
              </ul>
            </div>
            <div className="flex flex-wrap gap-2 whitespace-nowrap">
              <button className="btn-ghost btn-sm" onClick={() => setEditing(true)} data-testid="customer-edit-btn"><Pencil size={13} /> Edit</button>
              <button className="btn-ghost btn-sm" onClick={() => d.go("marketing")} data-testid="customer-send-offer-btn">Send offer</button>
              {["owner", "manager"].includes(d.user?.role) && <>
                <button className="btn-ghost btn-sm ml-auto" onClick={exportData} title="For a PDPA access request: everything held about this customer" data-testid="customer-export-btn"><Download size={13} /> Download data</button>
                <button className="btn-ghost btn-sm text-[var(--err)]" onClick={remove} title="For a PDPA deletion request" data-testid="customer-delete-btn"><Trash2 size={13} /> Erase</button>
              </>}
            </div>
          </div>
          <div className="space-y-4">
            <VisitForm customerId={c.id} outlets={outlets} onSaved={(data) => updated(data, "Visit recorded")} />
            <div>
              <p className="text-xs uppercase tracking-wider muted mb-3">Visits</p>
              {c.visits.length === 0 ? <p className="text-xs muted">No visits recorded yet.</p> : (
                <div className="max-h-72 overflow-y-auto pl-2"><ol className="relative border-l border-white/10 pl-5 space-y-3" data-testid="customer-visits">
                  {c.visits.map((v) => (
                    <li key={v.id} className="relative">
                      <span className="absolute -left-[26px] top-1 h-3 w-3 rounded-full border-2 border-white/30 bg-[var(--bg-2)]" />
                      <p className="font-medium">{money(v.amount)}{v.party_size ? <span className="muted font-normal"> · party of {v.party_size}</span> : null}</p>
                      <p className="text-[11px] muted">{fmtDateTime(v.visited_at)} · {v.outlet_name}{v.external_ref ? ` · Bill ${v.external_ref}` : ""}</p>
                    </li>
                  ))}
                </ol></div>
              )}
            </div>
          </div>
        </div>
      )}
    </Modal>
  );
};

const VisitForm = ({ customerId, outlets, onSaved }) => {
  const blank = () => ({ amount: "", visited_at: localNow(), party_size: "", external_ref: "", outlet_id: "" });
  const [f, setF] = useState(blank);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try {
      const r = await api.post(`/customers/${customerId}/visits`, {
        amount: f.amount === "" ? null : Number(f.amount),
        visited_at: businessLocalToIso(f.visited_at),
        party_size: f.party_size === "" ? null : Number(f.party_size),
        external_ref: f.external_ref,
        outlet_id: f.outlet_id || null,
      });
      setF(blank());
      onSaved(r.data);
    } catch (ex) {
      setErr(apiError(ex));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="card p-3 space-y-2" data-testid="visit-form">
      <p className="text-xs uppercase tracking-wider muted">Record a visit</p>
      <div className="grid grid-cols-2 gap-2">
        <input className="input h-9 text-xs num" type="number" min="0" step="0.01" placeholder="Bill amount (S$)" value={f.amount} onChange={set("amount")} data-testid="visit-amount" />
        <input className="input h-9 text-xs" type="datetime-local" max={localNow()} value={f.visited_at} onChange={set("visited_at")} required data-testid="visit-time" />
        <input className="input h-9 text-xs num" type="number" min="1" placeholder="Party size" value={f.party_size} onChange={set("party_size")} data-testid="visit-party" />
        <input className="input h-9 text-xs" placeholder="Bill no. (optional)" value={f.external_ref} onChange={set("external_ref")} data-testid="visit-ref" />
      </div>
      {outlets.length > 1 && (
        <select className="input h-9 text-xs appearance-none" value={f.outlet_id} onChange={set("outlet_id")} data-testid="visit-outlet">
          <option value="" className="bg-[#111]">{outlets[0].name}</option>
          {outlets.slice(1).map((o) => <option key={o.id} value={o.id} className="bg-[#111]">{o.name}</option>)}
        </select>
      )}
      {err && <p className="text-xs text-[var(--err)]" role="alert">{err}</p>}
      <button className="btn-gold btn-sm w-full" disabled={busy} data-testid="visit-submit">{busy ? "Saving…" : "Record visit"}</button>
    </form>
  );
};
