import { useEffect, useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { Check, Star } from "lucide-react";
import { useSeo } from "@/hooks/useSeo";
import { api, apiError } from "@/lib/api";
import { fmtDate } from "@/lib/time";
import { Qr } from "@/components/Qr";

// Pages customers open from a QR code on their phone: no account, a few seconds to fill in.
// Every page asks for marketing consent with unticked boxes (PDPA), using the business's own wording.

export const CHANNELS = [["whatsapp", "WhatsApp"], ["sms", "SMS"], ["email", "Email"]];
export const PLACEMENTS = ["table", "counter", "receipt", "delivery", "feedback", "wifi", "whatsapp", "poster", "link", "staff"];

const usePublicInfo = (slug) => {
  const [info, setInfo] = useState(null);
  useEffect(() => {
    api.get(`/public/${slug}`).then((r) => setInfo(r.data)).catch(() => setInfo(false));
  }, [slug]);
  return info;
};

const Shell = ({ info, children, testId }) => (
  <div className="min-h-screen bg-[var(--bg)] flex flex-col" data-testid={testId}>
    <main className="flex-1 w-full max-w-md mx-auto px-4 py-8">
      {info === null && <p className="text-sm muted text-center py-20">Loading…</p>}
      {info === false && <p className="text-sm text-center py-20" data-testid="public-not-found">This link isn't valid. Please ask the staff for help.</p>}
      {info && (
        <>
          <p className="eyebrow text-center" data-testid="public-business">{info.business_name}</p>
          <div className="card-2 p-6 mt-4">{children}</div>
        </>
      )}
    </main>
    <p className="text-center text-[11px] muted pb-6">Powered by Cinex360</p>
  </div>
);

const Err = ({ text }) => text ? <p className="text-sm text-[var(--err)] mt-3" role="alert" data-testid="public-error">{text}</p> : null;

export const ContactFields = ({ info, form, set, needPhone = true, askEmail = true, askName = true }) => (
  <div className="space-y-3">
    <label className="block">
      <span className="text-xs muted">Mobile number{needPhone ? "" : " (optional)"}</span>
      <input className="input mt-1" type="tel" inputMode="tel" autoComplete="tel" placeholder="9123 4567" required={needPhone}
             value={form.phone} onChange={set("phone")} data-testid="public-phone" />
    </label>
    {askName && (
      <label className="block">
        <span className="text-xs muted">First name (optional)</span>
        <input className="input mt-1" autoComplete="given-name" value={form.name} onChange={set("name")} data-testid="public-name" />
      </label>
    )}
    {askEmail && (
      <label className="block">
        <span className="text-xs muted">Email (optional)</span>
        <input className="input mt-1" type="email" autoComplete="email" value={form.email} onChange={set("email")} data-testid="public-email" />
      </label>
    )}
    <fieldset className="pt-1">
      <legend className="text-xs text-[var(--text-2)] leading-relaxed" data-testid="public-consent-text">{info.consent_text}</legend>
      <div className="flex flex-wrap gap-3 mt-2">
        {CHANNELS.map(([id, label]) => (
          <label key={id} className="inline-flex items-center gap-2 text-sm">
            <input type="checkbox" checked={form.consents.includes(id)} data-testid={`public-consent-${id}`}
                   onChange={(e) => set("consents")({ target: { value: e.target.checked ? [...form.consents, id] : form.consents.filter((c) => c !== id) } })} />
            {label}
          </label>
        ))}
      </div>
    </fieldset>
  </div>
);

const useContactForm = (extra = {}) => {
  const [form, setForm] = useState({ phone: "", name: "", email: "", consents: [], ...extra });
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const contact = () => ({
    phone: form.phone.trim() || null, name: form.name.trim() || null, email: form.email.trim() || null, consents: form.consents,
  });
  return { form, set, contact };
};

export const VoucherCard = ({ voucher, business }) => (
  <div className="text-center" data-testid="voucher-card">
    <p className="text-lg font-bold" data-testid="voucher-title">{voucher.title}</p>
    <p className="text-xs muted mt-1">Show this at {business} when you pay</p>
    <div className="flex justify-center mt-4"><Qr value={voucher.code} size={160} /></div>
    <p className="mt-3 text-3xl font-extrabold tracking-[0.25em] num" data-testid="voucher-code">{voucher.code}</p>
    <p className="text-xs muted mt-2">
      {voucher.status === "redeemed" ? `Used ${fmtDate(voucher.redeemed_at)}` : voucher.status === "expired" ? "This voucher has expired" : `Valid until ${fmtDate(voucher.expires_at)}`}
      {voucher.min_spend ? ` · Min spend S$${voucher.min_spend}` : ""}
    </p>
    {voucher.token && <a className="text-xs text-[var(--gold)] underline mt-3 inline-block" href={`/v/${voucher.token}`} data-testid="voucher-link">Open this voucher again later</a>}
  </div>
);

const Done = ({ title, children, testId }) => (
  <div className="text-center" data-testid={testId}>
    <div className="mx-auto w-12 h-12 rounded-full bg-[rgba(111,207,151,0.12)] grid place-items-center"><Check className="text-[var(--ok)]" /></div>
    <h1 className="text-xl font-bold mt-4">{title}</h1>
    <div className="mt-4">{children}</div>
  </div>
);

const Stamps = ({ stamps, target }) => (
  <div className="flex flex-wrap justify-center gap-2 mt-4" data-testid="stamp-dots">
    {Array.from({ length: target }, (_, i) => (
      <span key={i} className={`w-9 h-9 rounded-full border grid place-items-center ${i < stamps ? "bg-[var(--gold)] border-[var(--gold)] text-black" : "border-white/20"}`}>
        {i < stamps && <Check size={16} />}
      </span>
    ))}
  </div>
);

// /join/:slug?p=table&ref=ig_oct — the sign-up behind table cards, receipts, delivery inserts and links
export const JoinPage = () => {
  const { slug } = useParams();
  const [q] = useSearchParams();
  const info = usePublicInfo(slug);
  const { form, set, contact } = useContactForm({ birthday: "" });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [done, setDone] = useState(null);
  useSeo(info ? `Join ${info.business_name}` : "Join", "Sign up for offers.");

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try {
      const r = await api.post(`/public/${slug}/join`, {
        ...contact(), birthday: form.birthday || null, placement: PLACEMENTS.includes(q.get("p")) ? q.get("p") : "link", ref: q.get("ref") || null,
      });
      setDone(r.data);
    } catch (ex) { setErr(apiError(ex)); }
    setBusy(false);
  };

  return (
    <Shell info={info} testId="public-join">
      {info && (done ? (
        <Done title={done.first_name ? `Thanks, ${done.first_name}!` : "Thanks for joining!"} testId="join-done">
          {done.voucher ? <VoucherCard voucher={done.voucher} business={info.business_name} /> : <p className="text-sm text-[var(--text-2)]" data-testid="join-message">{done.message || "You're on the list."}</p>}
        </Done>
      ) : (
        <form onSubmit={submit}>
          <h1 className="text-xl font-bold" data-testid="join-headline">{info.welcome_offer ? `Get ${info.welcome_offer.title}` : `Join ${info.business_name}`}</h1>
          <p className="text-sm text-[var(--text-2)] mt-1 mb-5">Leave your number and we'll keep you posted on offers.</p>
          <ContactFields info={info} form={form} set={set} needPhone={!form.email} />
          <label className="block mt-3">
            <span className="text-xs muted">Birthday (optional, for a birthday treat)</span>
            <input className="input mt-1" type="date" value={form.birthday} onChange={set("birthday")} data-testid="public-birthday" />
          </label>
          <Err text={err} />
          <button className="btn-gold btn-md w-full mt-5" disabled={busy} data-testid="join-submit">{busy ? "Saving…" : info.welcome_offer ? "Get my voucher" : "Join"}</button>
          {info.whatsapp_link && <a href={info.whatsapp_link} className="btn-ghost btn-md w-full mt-3" data-testid="join-whatsapp">Or message us on WhatsApp</a>}
        </form>
      ))}
    </Shell>
  );
};

// /stamp/:slug — digital stamp card; the 4-digit code changes daily and is shown on the counter screen
export const StampPage = () => {
  const { slug } = useParams();
  const info = usePublicInfo(slug);
  const { form, set, contact } = useContactForm({ code: "" });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [done, setDone] = useState(null);
  useSeo(info ? `${info.business_name} stamp card` : "Stamp card", "Collect a stamp.");

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try {
      const { email, ...c } = contact();
      setDone((await api.post(`/public/${slug}/stamp`, { ...c, code: form.code.trim() })).data);
    } catch (ex) { setErr(apiError(ex)); }
    setBusy(false);
  };

  if (info && !info.stamps.enabled) return <Shell info={info}><p className="text-sm">This restaurant doesn't have a stamp card.</p></Shell>;
  return (
    <Shell info={info} testId="public-stamp">
      {info && (done ? (
        <Done title={done.reward ? "Your card is full!" : "Stamp added"} testId="stamp-done">
          <Stamps stamps={done.stamps} target={done.target} />
          <p className="text-sm text-[var(--text-2)] mt-3" data-testid="stamp-progress">{done.stamps} of {done.target} stamps</p>
          {done.reward && <div className="mt-5"><VoucherCard voucher={done.reward} business={info.business_name} /></div>}
        </Done>
      ) : (
        <form onSubmit={submit}>
          <h1 className="text-xl font-bold">Collect a stamp</h1>
          <p className="text-sm text-[var(--text-2)] mt-1 mb-5">{info.stamps.target} stamps = {info.stamps.reward_title}. Ask the staff for today's code.</p>
          <label className="block mb-3">
            <span className="text-xs muted">Today's code</span>
            <input className="input mt-1 text-center text-2xl tracking-[0.4em] num" inputMode="numeric" maxLength={4} required value={form.code} onChange={set("code")} data-testid="stamp-code" />
          </label>
          <ContactFields info={info} form={form} set={set} askEmail={false} />
          <Err text={err} />
          <button className="btn-gold btn-md w-full mt-5" disabled={busy} data-testid="stamp-submit">{busy ? "Saving…" : "Add my stamp"}</button>
        </form>
      ))}
    </Shell>
  );
};

// /claim/:slug?bill=R-100 — receipt QR: link this bill to me (and earn a stamp)
export const ClaimPage = () => {
  const { slug } = useParams();
  const [q] = useSearchParams();
  const info = usePublicInfo(slug);
  const { form, set, contact } = useContactForm({ bill: q.get("bill") || "" });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [done, setDone] = useState(null);
  useSeo(info ? `Claim your visit at ${info.business_name}` : "Claim your visit", "Claim your visit.");

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try {
      setDone((await api.post(`/public/${slug}/claim`, { ...contact(), bill_ref: form.bill.trim() })).data);
    } catch (ex) { setErr(apiError(ex)); }
    setBusy(false);
  };

  return (
    <Shell info={info} testId="public-claim">
      {info && (done ? (
        <Done title="Visit saved" testId="claim-done">
          <p className="text-sm text-[var(--text-2)]" data-testid="claim-status">
            {done.status === "matched" ? `We've added this bill${done.bill.amount != null ? ` (S$${done.bill.amount.toFixed(2)})` : ""} to your visits.` : "We'll add this bill to your visits once the restaurant's sales come in."}
          </p>
          {done.stamp && <><Stamps stamps={done.stamp.stamps} target={done.stamp.target} />{done.stamp.reward && <div className="mt-5"><VoucherCard voucher={done.stamp.reward} business={info.business_name} /></div>}</>}
        </Done>
      ) : (
        <form onSubmit={submit}>
          <h1 className="text-xl font-bold">Save this visit</h1>
          <p className="text-sm text-[var(--text-2)] mt-1 mb-5">Enter the bill number from your receipt{info.stamps.enabled ? " to collect a stamp" : ""}.</p>
          <label className="block mb-3">
            <span className="text-xs muted">Bill number</span>
            <input className="input mt-1" required value={form.bill} onChange={set("bill")} data-testid="claim-bill" />
          </label>
          <ContactFields info={info} form={form} set={set} />
          <Err text={err} />
          <button className="btn-gold btn-md w-full mt-5" disabled={busy} data-testid="claim-submit">{busy ? "Saving…" : "Save my visit"}</button>
        </form>
      ))}
    </Shell>
  );
};

// /feedback/:slug — private feedback; leaving contact details can earn a thank-you voucher
export const FeedbackPage = () => {
  const { slug } = useParams();
  const info = usePublicInfo(slug);
  const { form, set, contact } = useContactForm({ rating: 0, comment: "" });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [done, setDone] = useState(null);
  useSeo(info ? `Feedback for ${info.business_name}` : "Feedback", "Tell us how we did.");

  const submit = async (e) => {
    e.preventDefault();
    if (!form.rating) { setErr("Tap a star to rate your visit"); return; }
    setBusy(true); setErr("");
    try {
      setDone((await api.post(`/public/${slug}/feedback`, { ...contact(), rating: form.rating, comment: form.comment.trim() || null })).data);
    } catch (ex) { setErr(apiError(ex)); }
    setBusy(false);
  };

  return (
    <Shell info={info} testId="public-feedback">
      {info && (done ? (
        <Done title="Thank you for your feedback" testId="feedback-done">
          {done.voucher && <VoucherCard voucher={done.voucher} business={info.business_name} />}
        </Done>
      ) : (
        <form onSubmit={submit}>
          <h1 className="text-xl font-bold">How was your visit?</h1>
          <div className="flex gap-2 mt-4" role="radiogroup" aria-label="Rating">
            {[1, 2, 3, 4, 5].map((n) => (
              <button type="button" key={n} role="radio" aria-checked={form.rating === n} aria-label={`${n} star${n > 1 ? "s" : ""}`}
                      onClick={() => set("rating")({ target: { value: n } })} data-testid={`feedback-star-${n}`}>
                <Star size={32} className={n <= form.rating ? "fill-[var(--gold)] text-[var(--gold)]" : "text-white/30"} />
              </button>
            ))}
          </div>
          <label className="block mt-4">
            <span className="text-xs muted">Anything we should know? (only the restaurant sees this)</span>
            <textarea className="input mt-1 h-24 py-2" value={form.comment} onChange={set("comment")} data-testid="feedback-comment" />
          </label>
          <p className="text-sm font-semibold mt-5">{info.feedback_reward ? `Leave your number for ${info.feedback_reward} (optional)` : "Leave your number if you'd like a reply (optional)"}</p>
          <div className="mt-3"><ContactFields info={info} form={form} set={set} needPhone={false} /></div>
          <Err text={err} />
          <button className="btn-gold btn-md w-full mt-5" disabled={busy} data-testid="feedback-submit">{busy ? "Sending…" : "Send feedback"}</button>
        </form>
      ))}
    </Shell>
  );
};

// /v/:token — the voucher a customer was sent, to show at the counter
export const VoucherPage = () => {
  const { token } = useParams();
  const [v, setV] = useState(null);
  useEffect(() => { api.get(`/public/voucher/${token}`).then((r) => setV(r.data)).catch(() => setV(false)); }, [token]);
  useSeo("Your voucher", "Show this voucher at the counter.");
  const info = v ? { business_name: v.business_name } : v;
  return <Shell info={info} testId="public-voucher">{v && <VoucherCard voucher={v} business={v.business_name} />}</Shell>;
};

// /unsubscribe/:token — from the link in campaign emails. A button (not the page load) confirms,
// so email scanners that open links don't unsubscribe people by accident.
export const UnsubscribePage = () => {
  const { token } = useParams();
  const [state, setState] = useState(null);
  const [err, setErr] = useState("");
  useSeo("Unsubscribe", "Stop marketing emails.");
  const go = async () => {
    setErr("");
    try { setState((await api.post("/public/unsubscribe", { token })).data); } catch (ex) { setErr(apiError(ex)); }
  };
  return (
    <Shell info={{ business_name: state?.business_name || "" }} testId="public-unsubscribe">
      {state ? (
        <Done title="You're unsubscribed" testId="unsubscribe-done"><p className="text-sm text-[var(--text-2)]">You won't get marketing emails from {state.business_name} any more.</p></Done>
      ) : (
        <>
          <h1 className="text-xl font-bold">Stop marketing emails?</h1>
          <p className="text-sm text-[var(--text-2)] mt-2">You'll stop getting offers and news by email. You can sign up again any time.</p>
          <Err text={err} />
          <button className="btn-gold btn-md w-full mt-5" onClick={go} data-testid="unsubscribe-confirm">Unsubscribe</button>
        </>
      )}
    </Shell>
  );
};

// Access points add the guest device's details to the portal URL, each brand in its own words
export const deviceFromQuery = (q) => {
  const get = (...keys) => keys.map((k) => q.get(k)).find((v) => v) || undefined;
  return {
    mac: get("id", "clientMac", "client_mac", "mac"),            // UniFi: id; Omada: clientMac
    ap: get("ap", "apMac", "ap_mac"),
    ssid: get("ssid", "ssidName"),
    redirect_url: get("url", "redirectUrl", "redir", "orig_url"),
    token: get("tok", "token"),                                   // OpenNDS
    gateway: get("gatewayaddress", "gw_address", "gateway"),
    site: get("site"),
    radio_id: get("radioId"),
  };
};

// /wifi/:slug — the splash page guests see when they join the restaurant's WiFi
export const WifiPage = () => {
  const { slug } = useParams();
  const [q] = useSearchParams();
  const [info, setInfo] = useState(null);
  const { form, set, contact } = useContactForm({ terms: false, code: "" });
  const [start, setStart] = useState(null);
  const [done, setDone] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  useEffect(() => { api.get(`/public/${slug}/wifi`).then((r) => setInfo(r.data)).catch(() => setInfo(false)); }, [slug]);
  useSeo(info ? `${info.business_name} WiFi` : "WiFi", "Connect to the WiFi.");

  // Once connected, continue to the gateway's grant URL (generic) or the page the guest wanted
  useEffect(() => {
    if (!done) return;
    const next = done.redirect || (done.connected && done.continue_url);
    if (next) { const t = setTimeout(() => { window.location.href = next; }, done.voucher ? 6000 : 1500); return () => clearTimeout(t); }
  }, [done]);

  const begin = async (e) => {
    e.preventDefault();
    if (!form.terms) { setErr("Please accept the WiFi terms"); return; }
    setBusy(true); setErr("");
    try {
      const { phone, email, name, consents } = contact();
      const r = await api.post(`/public/${slug}/wifi/start`, { phone, email, name, consents, accept_terms: true, device: deviceFromQuery(q) });
      r.data.code_required ? setStart(r.data) : setDone(r.data);
    } catch (ex) { setErr(apiError(ex)); }
    setBusy(false);
  };
  const verify = async (e) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try { setDone((await api.post(`/public/${slug}/wifi/verify`, { login_id: start.login_id, code: form.code.trim() })).data); }
    catch (ex) { setErr(apiError(ex)); }
    setBusy(false);
  };

  return (
    <Shell info={info} testId="public-wifi">
      {info && (done ? (
        <Done title={done.connected ? "You're online" : "You're signed in"} testId="wifi-done">
          {done.message && <p className="text-sm text-[var(--warn)]" data-testid="wifi-message">{done.message}</p>}
          {done.voucher && <div className="mt-4"><VoucherCard voucher={done.voucher} business={info.business_name} /></div>}
        </Done>
      ) : start ? (
        <form onSubmit={verify}>
          <h1 className="text-xl font-bold">Enter your code</h1>
          <p className="text-sm text-[var(--text-2)] mt-1 mb-5">We sent a 6-digit code by {start.sent_to === "sms" ? "SMS" : "email"}.</p>
          <input className="input text-center text-2xl tracking-[0.4em] num" inputMode="numeric" maxLength={6} autoComplete="one-time-code" required value={form.code} onChange={set("code")} data-testid="wifi-code" />
          <Err text={err} />
          <button className="btn-gold btn-md w-full mt-5" disabled={busy} data-testid="wifi-verify">{busy ? "Checking…" : "Connect"}</button>
          <button type="button" className="text-xs muted underline mt-4 block mx-auto" onClick={() => { setStart(null); setErr(""); }}>Use a different number or email</button>
        </form>
      ) : (
        <form onSubmit={begin}>
          <h1 className="text-xl font-bold">Free WiFi{info.network_name ? ` · ${info.network_name}` : ""}</h1>
          <p className="text-sm text-[var(--text-2)] mt-1 mb-5">Enter your mobile number or email to connect{info.require_code ? ". We'll send you a code." : "."}</p>
          <ContactFields info={info} form={form} set={set} needPhone={!form.email} />
          <label className="flex items-start gap-2 text-xs text-[var(--text-2)] mt-4">
            <input type="checkbox" checked={form.terms} onChange={(e) => set("terms")({ target: { value: e.target.checked } })} data-testid="wifi-terms" />
            <span>I accept the WiFi terms: {info.terms} The marketing boxes above are optional and don't affect WiFi access.</span>
          </label>
          <Err text={err} />
          <button className="btn-gold btn-md w-full mt-5" disabled={busy} data-testid="wifi-start">{busy ? "Please wait…" : info.require_code ? "Send my code" : "Connect"}</button>
        </form>
      ))}
    </Shell>
  );
};
