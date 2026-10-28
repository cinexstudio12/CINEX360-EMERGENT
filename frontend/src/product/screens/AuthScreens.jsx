import { useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../AuthContext";
import { BusyButton, ErrorNote, Field } from "../components/ui";

function AuthFrame({ title, lede, children }) {
  return (
    <div className="auth-wrap">
      <p className="product-kicker">CINEX360</p>
      <h1>{title}</h1>
      <p className="quiet">{lede}</p>
      <div className="stack" style={{ marginTop: "1.25rem" }}>
        {children}
      </div>
    </div>
  );
}

export function LoginScreen() {
  const { token, ready, acceptSession } = useAuth();
  const navigate = useNavigate();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (ready && token) return <Navigate to="/app/today" replace />;

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const payload = await api("/auth/login", { method: "POST", body: { identifier, password } });
      acceptSession(payload);
      navigate("/app/today");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthFrame title="Welcome back" lede="Log in with the email or phone you used to create the outlet. You land on Today.">
      <form onSubmit={submit}>
        <Field label="Email or phone">
          <input value={identifier} onChange={(e) => setIdentifier(e.target.value)} autoComplete="username" required data-testid="login-identifier" />
        </Field>
        <Field label="Password">
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required data-testid="login-password" />
        </Field>
        <ErrorNote>{error}</ErrorNote>
        <BusyButton busy={busy} type="submit" data-testid="login-submit">
          Log in
        </BusyButton>
      </form>
      <p className="quiet">
        <Link to="/app/forgot">Forgot password</Link>
        {" · "}
        <Link to="/app/signup">Create an outlet</Link>
        {" · "}
        <Link to="/">Back to the site</Link>
      </p>
    </AuthFrame>
  );
}

export function SignupScreen() {
  const { token, ready, acceptSession } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ name: "", outlet_name: "", email: "", phone: "", password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (key) => (event) => setForm((current) => ({ ...current, [key]: event.target.value }));

  if (ready && token) return <Navigate to="/app/today" replace />;

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const payload = await api("/auth/signup", {
        method: "POST",
        body: {
          name: form.name,
          outlet_name: form.outlet_name,
          password: form.password,
          email: form.email.trim() || null,
          phone: form.phone.trim() || null,
        },
      });
      acceptSession(payload);
      navigate("/app/today");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthFrame
      title="Create your outlet"
      lede="One account is one outlet in this version. Currency and time zone are chosen next, not assumed."
    >
      <form onSubmit={submit}>
        <Field label="Your name">
          <input value={form.name} onChange={set("name")} required autoComplete="name" data-testid="signup-name" />
        </Field>
        <Field label="Outlet name">
          <input value={form.outlet_name} onChange={set("outlet_name")} required data-testid="signup-outlet" />
        </Field>
        <Field label="Email" hint="Email or phone is enough. You can fill in both.">
          <input type="email" value={form.email} onChange={set("email")} autoComplete="email" data-testid="signup-email" />
        </Field>
        <Field label="Phone" hint="Include the country code if you use a +. We do not add one for you.">
          <input value={form.phone} onChange={set("phone")} autoComplete="tel" inputMode="tel" data-testid="signup-phone" />
        </Field>
        <Field label="Password" hint="At least 8 characters.">
          <input type="password" value={form.password} onChange={set("password")} autoComplete="new-password" required minLength={8} data-testid="signup-password" />
        </Field>
        <ErrorNote>{error}</ErrorNote>
        <BusyButton busy={busy} type="submit" data-testid="signup-submit">
          Create outlet
        </BusyButton>
      </form>
      <p className="quiet">
        Already have an account? <Link to="/app/login">Log in</Link>
      </p>
    </AuthFrame>
  );
}

export function ForgotScreen() {
  const [identifier, setIdentifier] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      setResult(await api("/auth/forgot", { method: "POST", body: { identifier } }));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthFrame title="Reset access" lede="No email is sent in this build. In local development the reset token is shown here.">
      <form onSubmit={submit}>
        <Field label="Email or phone">
          <input value={identifier} onChange={(e) => setIdentifier(e.target.value)} required data-testid="forgot-identifier" />
        </Field>
        <ErrorNote>{error}</ErrorNote>
        <BusyButton busy={busy} type="submit" data-testid="forgot-submit">
          Create reset token
        </BusyButton>
      </form>
      {result ? (
        <div className="panel" data-testid="forgot-result">
          <p className="quiet">{result.message}</p>
          {result.reset_token ? (
            <>
              <p className="hint" style={{ marginTop: "0.6rem" }}>{result.dev_note}</p>
              <p style={{ marginTop: "0.8rem", wordBreak: "break-all" }}>
                <Link to={`/app/reset?token=${encodeURIComponent(result.reset_token)}`}>Continue to set a new password</Link>
              </p>
            </>
          ) : null}
        </div>
      ) : null}
      <p className="quiet">
        <Link to="/app/login">Back to log in</Link>
      </p>
    </AuthFrame>
  );
}

export function ResetScreen() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { acceptSession } = useAuth();
  const [token, setToken] = useState(params.get("token") || "");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const payload = await api("/auth/reset", { method: "POST", body: { token, password } });
      acceptSession(payload);
      navigate("/app/today");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthFrame title="Choose a new password" lede="This replaces the old password. You will be logged in on this phone.">
      <form onSubmit={submit}>
        <Field label="Reset token">
          <input value={token} onChange={(e) => setToken(e.target.value)} required data-testid="reset-token" />
        </Field>
        <Field label="New password">
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={8} data-testid="reset-password" />
        </Field>
        <ErrorNote>{error}</ErrorNote>
        <BusyButton busy={busy} type="submit" data-testid="reset-submit">
          Save password
        </BusyButton>
      </form>
    </AuthFrame>
  );
}
