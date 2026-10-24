import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { Eye, EyeOff } from "lucide-react";
import { useSeo } from "@/hooks/useSeo";
import { useAuth } from "@/auth/AuthContext";
import { apiError } from "@/lib/api";
import { Logo } from "@/components/site/primitives";

const AuthShell = ({ eyebrow, title, sub, children, footer }) => (
  <div className="min-h-screen bg-[var(--bg)] relative overflow-hidden flex flex-col">
    <div className="absolute inset-0 pointer-events-none" aria-hidden>
      <div className="absolute left-1/2 top-[-20%] h-[60vh] w-[80vw] -translate-x-1/2 rounded-full bg-[radial-gradient(ellipse_at_center,rgba(212,175,55,0.10),transparent_60%)]" />
    </div>
    <header className="container-x h-16 flex items-center relative">
      <Link to="/" aria-label="Cinex360 home" data-testid="auth-logo"><Logo /></Link>
    </header>
    <main className="flex-1 flex items-center justify-center px-4 py-10 relative">
      <div className="w-full max-w-md card-2 p-6 sm:p-8">
        <p className="eyebrow mb-3">{eyebrow}</p>
        <h1 className="h3">{title}</h1>
        {sub && <p className="text-sm text-[var(--text-2)] mt-2 leading-relaxed">{sub}</p>}
        {children}
      </div>
    </main>
    <p className="text-center text-sm text-[var(--text-2)] pb-10 relative">{footer}</p>
  </div>
);

const PasswordInput = ({ value, onChange, autoComplete, placeholder, testId }) => {
  const [show, setShow] = useState(false);
  return (
    <div className="relative">
      <input className="input pr-11" type={show ? "text" : "password"} placeholder={placeholder} required value={value} onChange={onChange} autoComplete={autoComplete} data-testid={testId} />
      <button type="button" onClick={() => setShow((v) => !v)} className="absolute right-2 top-1/2 -translate-y-1/2 p-2 text-[var(--text-3)] hover:text-white" aria-label={show ? "Hide password" : "Show password"}>
        {show ? <EyeOff size={16} /> : <Eye size={16} />}
      </button>
    </div>
  );
};

export const LoginPage = () => {
  useSeo("Log in | Cinex360", "Log in to your Cinex360 workspace.");
  const { user, login } = useAuth();
  const nav = useNavigate();
  const loc = useLocation();
  const [form, setForm] = useState({ email: "", password: "" });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  if (user) return <Navigate to="/" replace />;

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try {
      await login(form.email, form.password);
      nav(loc.state?.from || "/", { replace: true });
    } catch (ex) {
      setErr(apiError(ex));
      setBusy(false);
    }
  };

  return (
    <AuthShell eyebrow="Welcome back" title="Log in to Cinex360" footer={<>New to Cinex360? <Link to="/signup" className="text-[var(--gold)] font-semibold hover:underline" data-testid="login-to-signup-link">Create an account</Link></>}>
      <form onSubmit={submit} className="mt-7 flex flex-col gap-3" data-testid="login-form">
        <input className="input" type="email" placeholder="Work email" required autoComplete="email" value={form.email} onChange={set("email")} data-testid="login-email-input" />
        <PasswordInput placeholder="Password" autoComplete="current-password" value={form.password} onChange={set("password")} testId="login-password-input" />
        {err && <p className="text-xs text-[var(--err)]" role="alert" data-testid="login-error">{err}</p>}
        <button className="btn-gold btn-md mt-2" disabled={busy} data-testid="login-submit-btn">{busy ? "Logging in…" : "Log in"}</button>
      </form>
    </AuthShell>
  );
};

export const SignupPage = () => {
  useSeo("Sign up | Cinex360", "Create your Cinex360 workspace.");
  const { user, signup } = useAuth();
  const nav = useNavigate();
  const [form, setForm] = useState({ full_name: "", business_name: "", email: "", password: "" });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  if (user) return <Navigate to="/" replace />;

  const submit = async (e) => {
    e.preventDefault();
    if (form.password.length < 8) { setErr("Password must be at least 8 characters."); return; }
    setBusy(true); setErr("");
    try {
      await signup(form);
      nav("/", { replace: true });
    } catch (ex) {
      setErr(apiError(ex));
      setBusy(false);
    }
  };

  return (
    <AuthShell eyebrow="Get started" title="Create your workspace" sub="Set up Cinex360 for your restaurant, café or F&B brand." footer={<>Already have an account? <Link to="/login" className="text-[var(--gold)] font-semibold hover:underline" data-testid="signup-to-login-link">Log in</Link></>}>
      <form onSubmit={submit} className="mt-7 flex flex-col gap-3" data-testid="signup-form">
        <input className="input" placeholder="Your name" required autoComplete="name" value={form.full_name} onChange={set("full_name")} data-testid="signup-name-input" />
        <input className="input" placeholder="Business name" required autoComplete="organization" value={form.business_name} onChange={set("business_name")} data-testid="signup-business-input" />
        <input className="input" type="email" placeholder="Work email" required autoComplete="email" value={form.email} onChange={set("email")} data-testid="signup-email-input" />
        <PasswordInput placeholder="Password (at least 8 characters)" autoComplete="new-password" value={form.password} onChange={set("password")} testId="signup-password-input" />
        {err && <p className="text-xs text-[var(--err)]" role="alert" data-testid="signup-error">{err}</p>}
        <button className="btn-gold btn-md mt-2" disabled={busy} data-testid="signup-submit-btn">{busy ? "Creating account…" : "Create account"}</button>
        <p className="text-[11px] muted text-center">By signing up you agree to our <Link to="/legal/terms" className="underline hover:text-white">Terms</Link> and <Link to="/legal/privacy" className="underline hover:text-white">Privacy Policy</Link>.</p>
      </form>
    </AuthShell>
  );
};
