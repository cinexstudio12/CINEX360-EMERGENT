export function Field({ label, hint, children }) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
      {hint ? <small>{hint}</small> : null}
    </label>
  );
}

export function ErrorNote({ children }) {
  if (!children) return null;
  return (
    <p className="error-note" role="alert">
      {children}
    </p>
  );
}

export function BusyButton({ busy, children, className = "btn-gold btn-md", ...props }) {
  return (
    <button className={className} {...props} disabled={Boolean(busy || props.disabled)}>
      {busy ? "Please wait…" : children}
    </button>
  );
}
