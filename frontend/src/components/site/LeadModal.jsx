import { createContext, useCallback, useContext, useMemo, useState } from "react";
import axios from "axios";
import { X, Check } from "lucide-react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { API } from "@/lib/apiBase";
const LeadCtx = createContext(null);

const COPY = {
  demo: { title: "Book a demo", sub: "A 30-minute walkthrough of Cinex360 tailored to your business.", cta: "Book Demo" },
  early_access: { title: "Join early access", sub: "Be among the first F&B brands to run on Cinex360. Pricing shared before launch.", cta: "Join Early Access" },
  get_started: { title: "Get started", sub: "Tell us a little about your business and we'll set up your workspace.", cta: "Get Started" },
  sales: { title: "Talk to sales", sub: "Multi-outlet, franchise or group? Let's talk about your setup.", cta: "Talk to Sales" },
  contact: { title: "Contact us", sub: "Questions about security, data or partnerships — we'll reply within one business day.", cta: "Send" },
  login: { title: "Cinex360 is in early access", sub: "Accounts are being onboarded gradually. Explore the interactive demo now, or join early access.", cta: null },
};
const TYPES = ["Restaurant", "Café", "Bar", "Bakery", "QSR", "Cloud Kitchen", "Dessert / Beverage", "Restaurant Group", "Franchise"];

export const LeadProvider = ({ children }) => {
  const [type, setType] = useState(null);
  const open = useCallback((t = "demo") => setType(t), []);
  const close = useCallback(() => setType(null), []);
  const value = useMemo(() => ({ open, close, type }), [open, close, type]);
  return (
    <LeadCtx.Provider value={value}>
      {children}
      {type && <LeadModal type={type} onClose={close} />}
    </LeadCtx.Provider>
  );
};
export const useLead = () => useContext(LeadCtx);

const LeadModal = ({ type, onClose }) => {
  const c = COPY[type];
  const { open } = useContext(LeadCtx);
  const nav = useNavigate();
  const loc = useLocation();
  const [form, setForm] = useState({ name: "", email: "", business: "", business_type: "Restaurant", outlets: "1", message: "" });
  const [state, setState] = useState("idle");
  const [err, setErr] = useState("");
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    setState("loading"); setErr("");
    try {
      await axios.post(`${API}/leads`, { ...form, type, source_page: loc.pathname });
      setState("done");
    } catch (ex) {
      setState("idle");
      setErr(ex?.response?.data?.detail?.[0]?.msg || "Something went wrong. Please check your details and try again.");
    }
  };

  return (
    <div className="fixed inset-0 z-[100] flex items-end sm:items-center justify-center p-0 sm:p-6" role="dialog" aria-modal="true" data-testid="lead-modal">
      <button className="absolute inset-0 bg-black/70 backdrop-blur-sm" onClick={onClose} aria-label="Close" data-testid="lead-modal-backdrop" />
      <div className="relative w-full sm:max-w-md card-2 p-6 sm:p-8 rounded-b-none sm:rounded-2xl max-h-[92vh] overflow-y-auto">
        <button onClick={onClose} className="absolute right-4 top-4 p-2 rounded-full hover:bg-white/5" aria-label="Close" data-testid="lead-modal-close"><X size={18} /></button>
        {state === "done" ? (
          <div className="text-center py-6" data-testid="lead-success">
            <div className="mx-auto mb-5 h-14 w-14 rounded-full bg-[var(--gold)] text-black grid place-items-center"><Check size={26} /></div>
            <h3 className="h3">You're on the list</h3>
            <p className="lead mt-3">Thanks, {form.name.split(" ")[0]}. We'll reach out at {form.email} shortly.</p>
            <button className="btn-gold btn-md mt-8" onClick={() => { onClose(); nav("/demo"); }} data-testid="lead-success-demo-btn">Explore the demo</button>
          </div>
        ) : (
          <>
            <p className="eyebrow mb-3">Cinex360</p>
            <h3 className="h3">{c.title}</h3>
            <p className="text-sm text-[var(--text-2)] mt-2 leading-relaxed">{c.sub}</p>
            {type === "login" ? (
              <div className="mt-7 flex flex-col gap-3">
                <button className="btn-gold btn-md" onClick={() => { onClose(); nav("/demo"); }} data-testid="login-demo-btn">Open interactive demo</button>
                <button className="btn-ghost btn-md" onClick={() => open("early_access")} data-testid="login-early-access-btn">Join early access</button>
                <Link to="/app/login" onClick={onClose} className="text-sm text-center text-[var(--gold-2)]">Pilot owner sign in</Link>
              </div>
            ) : (
              <form onSubmit={submit} className="mt-7 flex flex-col gap-3" data-testid="lead-form">
                <input className="input" placeholder="Your name" required value={form.name} onChange={set("name")} data-testid="lead-name-input" />
                <input className="input" type="email" placeholder="Work email" required value={form.email} onChange={set("email")} data-testid="lead-email-input" />
                <input className="input" placeholder="Business name" value={form.business} onChange={set("business")} data-testid="lead-business-input" />
                <div className="grid grid-cols-2 gap-3">
                  <select className="input appearance-none" value={form.business_type} onChange={set("business_type")} data-testid="lead-type-select">
                    {TYPES.map((t) => <option key={t} value={t} className="bg-[#111]">{t}</option>)}
                  </select>
                  <select className="input appearance-none" value={form.outlets} onChange={set("outlets")} data-testid="lead-outlets-select">
                    {["1", "2–5", "6–20", "20+"].map((t) => <option key={t} value={t} className="bg-[#111]">{`${t} outlet${t === "1" ? "" : "s"}`}</option>)}
                  </select>
                </div>
                {(type === "sales" || type === "contact") && <textarea className="input h-24 py-3 resize-none" placeholder="Anything we should know?" value={form.message} onChange={set("message")} data-testid="lead-message-input" />}
                {err && <p className="text-xs text-[var(--err)]" data-testid="lead-error">{err}</p>}
                <button className="btn-gold btn-md mt-2" disabled={state === "loading"} data-testid="lead-submit-btn">{state === "loading" ? "Sending…" : c.cta}</button>
                <p className="text-[11px] muted text-center">No spam. We only use this to contact you about Cinex360.</p>
              </form>
            )}
          </>
        )}
      </div>
    </div>
  );
};
