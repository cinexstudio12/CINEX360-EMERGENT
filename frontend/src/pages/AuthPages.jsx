import { useEffect, useRef, useState } from "react";
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { Check, Eye, EyeOff } from "lucide-react";
import { useSeo } from "@/hooks/useSeo";
import { useAuth } from "@/auth/AuthContext";
import { api, apiError } from "@/lib/api";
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
      {loc.state?.notice && <p className="mt-5 text-sm text-[var(--ok)] flex items-center gap-2" role="status" data-testid="login-notice"><Check size={14} /> {loc.state.notice}</p>}
      <form onSubmit={submit} className="mt-7 flex flex-col gap-3" data-testid="login-form">
        <input className="input" type="email" placeholder="Work email" required autoComplete="email" value={form.email} onChange={set("email")} data-testid="login-email-input" />
        <PasswordInput placeholder="Password" autoComplete="current-password" value={form.password} onChange={set("password")} testId="login-password-input" />
        <Link to="/forgot-password" className="text-xs text-[var(--text-2)] hover:text-white self-end -mt-1" data-testid="forgot-password-link">Forgot password?</Link>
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

const Done = ({ children, testId }) => (
  <div className="mt-7 text-center" data-testid={testId}>
    <div className="mx-auto mb-5 h-12 w-12 rounded-full bg-[var(--gold)] text-black grid place-items-center"><Check size={22} /></div>
    {children}
  </div>
);

export const ForgotPasswordPage = () => {
  useSeo("Forgot password | Cinex360", "Reset your Cinex360 password.");
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [err, setErr] = useState("");

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try {
      await api.post("/auth/forgot-password", { email });
      setSent(true);
    } catch (ex) { setErr(apiError(ex)); }
    finally { setBusy(false); }
  };

  return (
    <AuthShell eyebrow="Forgot password" title="Reset your password" sub={sent ? null : "Enter your email and we'll send you a link to choose a new password."} footer={<>Remembered it? <Link to="/login" className="text-[var(--gold)] font-semibold hover:underline">Log in</Link></>}>
      {sent ? (
        <Done testId="forgot-sent"><p className="text-sm text-[var(--text-2)] leading-relaxed">If an account exists for <span className="text-white">{email}</span>, we've sent a link to reset the password. It works for 30 minutes.</p></Done>
      ) : (
        <form onSubmit={submit} className="mt-7 flex flex-col gap-3" data-testid="forgot-form">
          <input className="input" type="email" placeholder="Work email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} data-testid="forgot-email-input" />
          {err && <p className="text-xs text-[var(--err)]" role="alert">{err}</p>}
          <button className="btn-gold btn-md mt-2" disabled={busy} data-testid="forgot-submit-btn">{busy ? "Sending…" : "Send reset link"}</button>
        </form>
      )}
    </AuthShell>
  );
};

export const ResetPasswordPage = () => {
  useSeo("Choose a new password | Cinex360", "Choose a new Cinex360 password.");
  const [sp] = useSearchParams();
  const nav = useNavigate();
  const { setUser } = useAuth();
  const [form, setForm] = useState({ password: "", confirm: "" });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    if (form.password.length < 8) { setErr("Password must be at least 8 characters."); return; }
    if (form.password !== form.confirm) { setErr("The passwords don't match."); return; }
    setBusy(true); setErr("");
    try {
      await api.post("/auth/reset-password", { token: sp.get("token") || "", password: form.password });
      setUser(null);  // every session was signed out
      nav("/login", { replace: true, state: { notice: "Password changed. Log in with your new password." } });
    } catch (ex) { setErr(apiError(ex)); setBusy(false); }
  };

  return (
    <AuthShell eyebrow="Reset password" title="Choose a new password" sub="You'll be signed out of every device, then you can log in with the new password." footer={<Link to="/forgot-password" className="text-[var(--gold)] font-semibold hover:underline">Need a new link?</Link>}>
      <form onSubmit={submit} className="mt-7 flex flex-col gap-3" data-testid="reset-form">
        <PasswordInput placeholder="New password (at least 8 characters)" autoComplete="new-password" value={form.password} onChange={set("password")} testId="reset-password-input" />
        <PasswordInput placeholder="Type it again" autoComplete="new-password" value={form.confirm} onChange={set("confirm")} testId="reset-confirm-input" />
        {err && <p className="text-xs text-[var(--err)]" role="alert" data-testid="reset-error">{err}</p>}
        <button className="btn-gold btn-md mt-2" disabled={busy} data-testid="reset-submit-btn">{busy ? "Saving…" : "Save new password"}</button>
      </form>
    </AuthShell>
  );
};

export const VerifyEmailPage = () => {
  useSeo("Confirm email | Cinex360", "Confirm your email for Cinex360.");
  const [sp] = useSearchParams();
  const { user, setUser } = useAuth();
  const [state, setState] = useState("checking");
  const [err, setErr] = useState("");
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;  // the link can only be used once, so never call twice
    started.current = true;
    api.post("/auth/verify-email", { token: sp.get("token") || "" })
      .then((r) => { setState("done"); setUser((u) => (u && u.id === r.data.id ? r.data : u)); })
      .catch((ex) => { setState("error"); setErr(apiError(ex)); });
  }, [sp, setUser]);

  return (
    <AuthShell eyebrow="Confirm email" title={state === "done" ? "Email confirmed" : state === "error" ? "Link not valid" : "Confirming…"} footer={null}>
      {state === "done" && <Done testId="verify-done"><p className="text-sm text-[var(--text-2)]">Thanks, your email address is confirmed.</p><Link to={user ? "/" : "/login"} className="btn-gold btn-md mt-6">{user ? "Go to my workspace" : "Log in"}</Link></Done>}
      {state === "error" && <div className="mt-6" data-testid="verify-error"><p className="text-sm text-[var(--err)]">{err}</p><p className="text-sm text-[var(--text-2)] mt-3">{user ? "You can ask for a new link from the banner in your workspace." : "Log in to ask for a new link."}</p><Link to={user ? "/" : "/login"} className="btn-ghost btn-md mt-6">{user ? "Go to my workspace" : "Log in"}</Link></div>}
    </AuthShell>
  );
};

export const AcceptInvitePage = () => {
  useSeo("Join your team | Cinex360", "Accept your invitation to Cinex360.");
  const [sp] = useSearchParams();
  const token = sp.get("token") || "";
  const nav = useNavigate();
  const { user, setUser, logout } = useAuth();
  const [info, setInfo] = useState(null);
  const [err, setErr] = useState("");
  const [form, setForm] = useState({ full_name: "", password: "" });
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  useEffect(() => {
    api.get(`/auth/invitations/${encodeURIComponent(token)}`).then((r) => setInfo(r.data)).catch((ex) => setErr(apiError(ex)));
  }, [token]);

  const submit = async (e) => {
    e.preventDefault();
    if (form.password.length < 8) { setErr("Password must be at least 8 characters."); return; }
    setBusy(true); setErr("");
    try {
      const r = await api.post("/auth/accept-invitation", { token, ...form });
      setUser(r.data);
      nav("/", { replace: true });
    } catch (ex) { setErr(apiError(ex)); setBusy(false); }
  };

  return (
    <AuthShell eyebrow="Join your team" title={info ? `Join ${info.business_name}` : "Your invitation"} sub={info ? `${info.invited_by || "Your team"} invited you to Cinex360 as ${info.role}.` : null} footer={<>Already have an account? <Link to="/login" className="text-[var(--gold)] font-semibold hover:underline">Log in</Link></>}>
      {!info && err && <p className="mt-6 text-sm text-[var(--err)]" role="alert" data-testid="invite-error">{err}</p>}
      {info && user && (
        <div className="mt-6 text-sm text-[var(--text-2)]">You're logged in as {user.email}. Log out first to accept this invitation for {info.email}.
          <button className="btn-ghost btn-md mt-5 w-full" onClick={logout}>Log out</button>
        </div>
      )}
      {info && !user && (
        <form onSubmit={submit} className="mt-7 flex flex-col gap-3" data-testid="invite-form">
          <input className="input opacity-70" value={info.email} disabled aria-label="Email" />
          <input className="input" placeholder="Your name" required autoComplete="name" value={form.full_name} onChange={set("full_name")} data-testid="invite-name-input" />
          <PasswordInput placeholder="Choose a password (at least 8 characters)" autoComplete="new-password" value={form.password} onChange={set("password")} testId="invite-password-input" />
          {err && <p className="text-xs text-[var(--err)]" role="alert">{err}</p>}
          <button className="btn-gold btn-md mt-2" disabled={busy} data-testid="invite-submit-btn">{busy ? "Joining…" : "Join the team"}</button>
        </form>
      )}
    </AuthShell>
  );
};
