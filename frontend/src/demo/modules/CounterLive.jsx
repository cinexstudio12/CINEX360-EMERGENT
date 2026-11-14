import { useEffect, useRef, useState } from "react";
import { Camera, Check, Search, Ticket, X } from "lucide-react";
import { useDemo } from "../DemoContext";
import { Panel, Pill } from "../ui";
import { api, apiError } from "@/lib/api";
import { fmtDate } from "@/lib/time";

// Counter screen: record a visit with the bill, redeem a voucher and add a stamp in a few seconds.
// Every role can use it, including staff.

const EMPTY = { phone: "", name: "", amount: "", party_size: "", bill_ref: "", voucher_code: "", add_stamp: false, outlet_id: "" };

// Camera scan of a voucher QR code, where the browser supports it (Chrome/Edge on Android, recent Safari)
export const canScan = () => typeof window !== "undefined" && "BarcodeDetector" in window && !!navigator.mediaDevices?.getUserMedia;

const Scanner = ({ onCode, onClose }) => {
  const video = useRef(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    let stream, timer, live = true;
    (async () => {
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
        if (!live) return;
        video.current.srcObject = stream;
        await video.current.play();
        const detector = new window.BarcodeDetector({ formats: ["qr_code"] });
        timer = setInterval(async () => {
          const found = await detector.detect(video.current).catch(() => []);
          if (found[0]?.rawValue) { onCode(found[0].rawValue); }
        }, 300);
      } catch { setErr("Couldn't open the camera. Type the code instead."); }
    })();
    return () => { live = false; clearInterval(timer); stream?.getTracks().forEach((t) => t.stop()); };
  }, [onCode]);
  return (
    <div className="relative mt-3" data-testid="counter-scanner">
      <video ref={video} className="w-full rounded-xl bg-black aspect-video object-cover" muted playsInline />
      <button type="button" onClick={onClose} className="absolute top-2 right-2 p-1.5 rounded-full bg-black/60" aria-label="Close camera"><X size={16} /></button>
      {err && <p className="text-xs text-[var(--err)] mt-2">{err}</p>}
    </div>
  );
};

// Voucher QR codes hold the code; voucher links (/v/<token>) are not codes, so only take short values
export const codeFromScan = (raw) => {
  const v = String(raw || "").trim();
  return /^[A-Za-z0-9-]{4,20}$/.test(v) ? v.toUpperCase() : null;
};

const CounterLive = () => {
  const d = useDemo();
  const [today, setToday] = useState(null);
  const [outlets, setOutlets] = useState([]);
  const [form, setForm] = useState(EMPTY);
  const [found, setFound] = useState(null);
  const [voucher, setVoucher] = useState(null);
  const [scan, setScan] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [last, setLast] = useState(null);
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value }));

  useEffect(() => {
    api.get("/counter/today").then((r) => setToday(r.data)).catch(() => setToday(false));
    api.get("/outlets").then((r) => setOutlets(r.data)).catch(() => setOutlets([]));
  }, []);

  const lookup = async () => {
    if (!form.phone.trim()) return;
    setErr("");
    try { setFound((await api.get("/counter/lookup", { params: { phone: form.phone } })).data); } catch (ex) { setErr(apiError(ex)); }
  };

  const checkVoucher = async (code) => {
    const c = (code ?? form.voucher_code).trim();
    if (!c) return;
    setErr(""); setForm((f) => ({ ...f, voucher_code: c }));
    try { setVoucher((await api.get(`/counter/vouchers/${encodeURIComponent(c)}`)).data); } catch (ex) { setVoucher(null); setErr(apiError(ex)); }
  };

  const onScan = (raw) => { const c = codeFromScan(raw); if (c) { setScan(false); checkVoucher(c); } };

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try {
      const r = await api.post("/counter/visit", {
        phone: form.phone || null, name: form.name || null, amount: form.amount === "" ? null : Number(form.amount),
        party_size: form.party_size === "" ? null : Number(form.party_size), bill_ref: form.bill_ref || null,
        voucher_code: form.voucher_code || null, add_stamp: form.add_stamp, outlet_id: form.outlet_id || null,
      });
      setLast(r.data);
      setForm({ ...EMPTY, outlet_id: form.outlet_id });
      setFound(null); setVoucher(null);
      d.notify("Visit saved");
    } catch (ex) { setErr(apiError(ex)); }
    setBusy(false);
  };

  return (
    <div className="space-y-6" data-testid="counter-live">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Counter</h1><p className="text-sm muted mt-1">Record a visit, redeem a voucher or add a stamp.</p></div>
        {today?.stamps_enabled && (
          <div className="card-2 px-5 py-3 text-center" data-testid="counter-stamp-code">
            <p className="text-[10px] uppercase tracking-wider muted">Today's stamp code</p>
            <p className="text-3xl font-extrabold tracking-[0.3em] num text-[var(--gold)]" data-testid="counter-stamp-code-value">{today.stamp_code}</p>
          </div>
        )}
      </div>

      <div className="grid lg:grid-cols-[1fr_340px] gap-6">
        <Panel title="New visit">
          <form onSubmit={submit} className="space-y-4" data-testid="counter-form">
            <div className="grid sm:grid-cols-2 gap-3">
              <label className="block">
                <span className="text-xs muted">Customer's mobile</span>
                <div className="flex gap-2 mt-1">
                  <input className="input" type="tel" inputMode="tel" placeholder="9123 4567" value={form.phone} onChange={set("phone")} onBlur={lookup} data-testid="counter-phone" />
                  <button type="button" className="btn-ghost btn-md shrink-0" onClick={lookup} aria-label="Look up customer" data-testid="counter-lookup"><Search size={16} /></button>
                </div>
              </label>
              <label className="block">
                <span className="text-xs muted">Name (new customers)</span>
                <input className="input mt-1" value={form.name} onChange={set("name")} data-testid="counter-name" />
              </label>
              <label className="block">
                <span className="text-xs muted">Amount paid (S$)</span>
                <input className="input mt-1 num" type="number" step="0.01" min="0" inputMode="decimal" value={form.amount} onChange={set("amount")} data-testid="counter-amount" />
              </label>
              <label className="block">
                <span className="text-xs muted">Party size</span>
                <input className="input mt-1 num" type="number" min="1" value={form.party_size} onChange={set("party_size")} data-testid="counter-party" />
              </label>
              <label className="block">
                <span className="text-xs muted">Bill number (optional)</span>
                <input className="input mt-1" value={form.bill_ref} onChange={set("bill_ref")} data-testid="counter-bill" />
              </label>
              {outlets.length > 1 && (
                <label className="block">
                  <span className="text-xs muted">Outlet</span>
                  <select className="input mt-1" value={form.outlet_id} onChange={set("outlet_id")} data-testid="counter-outlet">
                    <option value="">{outlets[0].name}</option>
                    {outlets.slice(1).map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
                  </select>
                </label>
              )}
            </div>

            <div>
              <span className="text-xs muted">Voucher code</span>
              <div className="flex gap-2 mt-1">
                <input className="input uppercase tracking-widest" value={form.voucher_code} onChange={(e) => { set("voucher_code")(e); setVoucher(null); }} onBlur={() => checkVoucher()} data-testid="counter-voucher" />
                {canScan() && <button type="button" className="btn-ghost btn-md shrink-0" onClick={() => setScan((s) => !s)} data-testid="counter-scan"><Camera size={16} /> Scan</button>}
              </div>
              {scan && <Scanner onCode={onScan} onClose={() => setScan(false)} />}
              {voucher && (
                <div className="mt-2 card-2 p-3 text-sm flex items-center gap-3" data-testid="counter-voucher-info">
                  <Ticket size={16} className="text-[var(--gold)]" />
                  <span className="flex-1"><b>{voucher.title}</b> · {voucher.customer.name || voucher.customer.phone}{voucher.min_spend ? ` · min S$${voucher.min_spend}` : ""}</span>
                  <Pill tone={voucher.status === "active" ? "ok" : "err"}>{voucher.status}</Pill>
                </div>
              )}
            </div>

            {today?.stamps_enabled && (
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={form.add_stamp} onChange={set("add_stamp")} data-testid="counter-add-stamp" /> Add a stamp to their card
              </label>
            )}
            {err && <p className="text-sm text-[var(--err)]" role="alert" data-testid="counter-error">{err}</p>}
            <button className="btn-gold btn-md" disabled={busy} data-testid="counter-submit">{busy ? "Saving…" : "Save visit"}</button>
          </form>
        </Panel>

        <div className="space-y-6">
          {found && (
            <Panel title={found.found ? (found.customer.name || found.phone) : "New customer"} testId="counter-customer">
              {found.found ? (
                <div className="space-y-3 text-sm">
                  <p className="muted">{found.customer.visit_count} visit{found.customer.visit_count === 1 ? "" : "s"}</p>
                  {found.stamps && <p data-testid="counter-customer-stamps">Stamps: {found.stamps.stamps} / {found.stamps.target}</p>}
                  {found.vouchers.length ? found.vouchers.map((v) => (
                    <button type="button" key={v.id} onClick={() => { setForm((f) => ({ ...f, voucher_code: v.code })); setVoucher({ ...v, customer: { name: found.customer.name, phone: found.phone } }); }}
                            className="w-full card-2 p-3 text-left hover:border-[var(--line-gold)]" data-testid="counter-customer-voucher">
                      <b>{v.title}</b><span className="block text-xs muted">{v.code} · until {fmtDate(v.expires_at)} · tap to use</span>
                    </button>
                  )) : <p className="muted">No active vouchers.</p>}
                </div>
              ) : <p className="text-sm muted">{found.phone} isn't a customer yet. Saving the visit adds them.</p>}
            </Panel>
          )}
          {last && (
            <Panel title="Saved" testId="counter-last">
              <div className="text-sm space-y-1.5">
                <p className="flex items-center gap-2"><Check size={16} className="text-[var(--ok)]" /> Visit recorded{last.customer ? ` for ${last.customer.name || last.customer.phone}` : ""}</p>
                {last.voucher && <p data-testid="counter-last-voucher">Voucher {last.voucher.code} redeemed{last.voucher.discount_given != null ? ` (S$${last.voucher.discount_given.toFixed(2)} off)` : ""}</p>}
                {last.stamp && (last.stamp.already_today ? <p className="muted">Already stamped today</p> : <p data-testid="counter-last-stamp">Stamp {last.stamp.stamps} of {last.stamp.target}{last.stamp.reward ? ` · reward issued: ${last.stamp.reward.title}` : ""}</p>)}
              </div>
            </Panel>
          )}
        </div>
      </div>
    </div>
  );
};

export default CounterLive;
