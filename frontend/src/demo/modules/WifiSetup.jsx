import { useEffect, useState } from "react";
import { Copy } from "lucide-react";
import { useDemo } from "../DemoContext";
import { Empty, Panel, Pill, Seg, Table } from "../ui";
import { api, apiError } from "@/lib/api";
import { fmtDateTime } from "@/lib/time";

// Guest WiFi sign-up: settings, a setup guide per WiFi brand, and recent sign-ins.

export const GUIDES = {
  unifi: {
    name: "Ubiquiti UniFi",
    steps: [
      "In UniFi Network, open Settings → Hotspot (or Profiles → Hotspot Portal) and turn on the guest portal for your guest WiFi network.",
      "Set Authentication to External Portal Server, and enter the portal address below (use its IP if UniFi asks for one).",
      "Under Pre-Authorization Access (Allowed Hosts), add this app's address so guests can load the sign-in page before they're online.",
      "Create a local admin account on the UniFi console just for Cinex360 (limited admin with Hotspot rights), and enter its details below.",
      "Press Test connection, then join the guest WiFi on a phone to try it.",
    ],
  },
  omada: {
    name: "TP-Link Omada",
    steps: [
      "In the Omada controller, open Settings → Authentication → Portal, add a portal for your guest SSID and pick External Portal Server.",
      "Enter the portal address below as the External Portal URL.",
      "Under Access Control → Pre-Authentication Access, allow this app's address.",
      "Create a Hotspot Operator (Hotspot Manager → Operators) for Cinex360 and enter its name and password below, with your controller ID (in the controller URL).",
      "Press Test connection, then try it from a phone.",
    ],
  },
  generic: {
    name: "Other (OpenNDS, MikroTik and similar)",
    steps: [
      "In your router's captive portal or hotspot settings, set the external splash / login page to the portal address below.",
      "Allow this app's address before login (walled garden / pre-auth allow list).",
      "Enter the router's grant URL below, which lets a device online once the guest has signed in. Placeholders: {token} {mac} {gateway} {redirect_url} {minutes}. For OpenNDS (FAS level 0): http://{gateway}/opennds_auth/?tok={token}&redir={redirect_url}",
      "Basic home routers usually can't do this. Restaurants with one may need a business access point (UniFi or Omada start from about S$120).",
    ],
  },
};

const WifiSetup = () => {
  const d = useDemo();
  const [data, setData] = useState(null);
  const [s, setS] = useState(null);
  const [outlets, setOutlets] = useState([]);
  const [err, setErr] = useState("");
  const [test, setTest] = useState(null);
  const [logins, setLogins] = useState(null);
  useEffect(() => {
    api.get("/wifi/settings").then((r) => { setData(r.data); setS(r.data.settings); }).catch(() => setData(false));
    api.get("/outlets").then((r) => setOutlets(r.data)).catch(() => {});
    api.get("/wifi/logins").then((r) => setLogins(r.data)).catch(() => setLogins([]));
  }, []);
  if (data === false) return <Panel><p className="text-sm">Couldn't load WiFi settings.</p></Panel>;
  if (!s) return <Empty text="Loading…" />;

  const portal = `${window.location.origin}/wifi/${data.public_slug}`;
  const set = (k) => (e) => setS({ ...s, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  const setB = (brand, k) => (e) => setS({ ...s, [brand]: { ...s[brand], [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value } });
  const save = async () => {
    setErr("");
    const strip = ({ password_set, ...x }) => x; // eslint-disable-line no-unused-vars
    try {
      const r = await api.put("/wifi/settings", {
        ...s, session_minutes: Number(s.session_minutes), outlet_id: s.outlet_id || null, success_url: s.success_url || null,
        network_name: s.network_name || null, unifi: strip(s.unifi), omada: strip(s.omada),
      });
      setS(r.data.settings); d.notify("WiFi settings saved");
    } catch (ex) { setErr(apiError(ex)); }
  };
  const runTest = async () => { setTest(null); await save(); setTest((await api.post("/wifi/test")).data); };
  const guide = GUIDES[s.brand];

  return (
    <div className="space-y-6" data-testid="wifi-setup">
      <Panel title="Guest WiFi sign-up" sub="Guests sign in to your WiFi with their number or email. Each sign-in counts as a visit; marketing consent is a separate, optional tick."
             right={<Pill tone={s.enabled ? "ok" : "muted"}>{s.enabled ? "On" : "Off"}</Pill>}>
        <div className="grid sm:grid-cols-2 gap-3 text-sm">
          <label className="flex items-center gap-2 sm:col-span-2"><input type="checkbox" checked={s.enabled} onChange={set("enabled")} data-testid="wifi-enabled" /> Turned on</label>
          <div className="sm:col-span-2">
            <span className="text-xs muted">Portal address (enter this in your WiFi system)</span>
            <div className="flex gap-2 mt-1">
              <input className="input" readOnly value={portal} data-testid="wifi-portal-url" />
              <button className="btn-ghost btn-md shrink-0" onClick={() => navigator.clipboard?.writeText(portal).then(() => d.notify("Copied"), () => {})}><Copy size={14} /></button>
            </div>
          </div>
          <label className="block"><span className="text-xs muted">WiFi network name (shown to guests)</span><input className="input mt-1" value={s.network_name || ""} onChange={set("network_name")} /></label>
          <label className="block"><span className="text-xs muted">Session length (minutes)</span><input className="input mt-1 num" type="number" min="15" max="1440" value={s.session_minutes} onChange={set("session_minutes")} /></label>
          <label className="flex items-center gap-2 sm:col-span-2"><input type="checkbox" checked={s.require_code} onChange={set("require_code")} data-testid="wifi-require-code" /> Check the number or email with a one-time code (SMS codes cost about S$0.05 each; email is free)</label>
          {outlets.length > 1 && (
            <label className="block"><span className="text-xs muted">Outlet with this WiFi</span>
              <select className="input mt-1" value={s.outlet_id || ""} onChange={set("outlet_id")}>{outlets.map((o, i) => <option key={o.id} value={i === 0 ? "" : o.id}>{o.name}</option>)}</select>
            </label>
          )}
          <label className="block"><span className="text-xs muted">Page after sign-in (optional, e.g. your menu)</span><input className="input mt-1" placeholder="https://" value={s.success_url || ""} onChange={set("success_url")} /></label>
          <label className="block sm:col-span-2"><span className="text-xs muted">WiFi terms</span><textarea className="input mt-1 h-16 py-2" value={s.terms} onChange={set("terms")} /></label>
        </div>
      </Panel>

      <Panel title="Your WiFi system" right={<Seg options={Object.entries(GUIDES).map(([k, g]) => [k, g.name.split(" (")[0]])} value={s.brand} onChange={(v) => setS({ ...s, brand: v })} testId="wifi-brand" />}>
        <ol className="list-decimal pl-5 space-y-2 text-sm text-[var(--text-2)]" data-testid="wifi-guide">{guide.steps.map((x) => <li key={x}>{x}</li>)}</ol>
        <div className="grid sm:grid-cols-2 gap-3 mt-5 text-sm">
          {s.brand === "generic" && <label className="block sm:col-span-2"><span className="text-xs muted">Grant URL</span><input className="input mt-1" value={s.generic.grant_url || ""} onChange={setB("generic", "grant_url")} data-testid="wifi-grant-url" /></label>}
          {s.brand !== "generic" && (
            <>
              <label className="block"><span className="text-xs muted">Controller address</span><input className="input mt-1" placeholder="https://192.168.1.2" value={s[s.brand].controller_url || ""} onChange={setB(s.brand, "controller_url")} /></label>
              {s.brand === "omada" && <label className="block"><span className="text-xs muted">Controller ID</span><input className="input mt-1" value={s.omada.omadac_id || ""} onChange={setB("omada", "omadac_id")} /></label>}
              <label className="block"><span className="text-xs muted">Site</span><input className="input mt-1" value={s[s.brand].site || ""} onChange={setB(s.brand, "site")} /></label>
              <label className="block"><span className="text-xs muted">{s.brand === "omada" ? "Operator name" : "Username"}</span><input className="input mt-1" autoComplete="off" value={s[s.brand].username || ""} onChange={setB(s.brand, "username")} /></label>
              <label className="block"><span className="text-xs muted">Password {s[s.brand].password_set && "(saved; leave empty to keep)"}</span><input className="input mt-1" type="password" autoComplete="new-password" value={s[s.brand].password || ""} onChange={setB(s.brand, "password")} /></label>
              {s.brand === "unifi" && <label className="flex items-center gap-2"><input type="checkbox" checked={s.unifi.unifi_os} onChange={setB("unifi", "unifi_os")} /> UniFi OS console (Cloud Key Gen2, UDM, UCG)</label>}
            </>
          )}
        </div>
        {err && <p className="text-sm text-[var(--err)] mt-3" role="alert">{err}</p>}
        <div className="flex gap-3 mt-5">
          <button className="btn-gold btn-md" onClick={save} data-testid="wifi-save">Save</button>
          <button className="btn-ghost btn-md" onClick={runTest} data-testid="wifi-test">Test connection</button>
        </div>
        {test && <p className={`text-sm mt-3 ${test.ok ? "text-[var(--ok)]" : "text-[var(--err)]"}`} data-testid="wifi-test-result">{test.message}</p>}
      </Panel>

      <Panel title="Recent WiFi sign-ins">
        {!logins ? <Empty text="Loading…" /> : logins.length === 0 ? <Empty text="No sign-ins yet." /> : (
          <Table testId="wifi-logins" cols={["When", "Guest", "Code checked", "Online", "Marketing"]}
                 rows={logins.map((x) => ({ cells: [fmtDateTime(x.created_at), x.customer || x.contact, x.verified ? "Yes" : "No",
                   x.authorized ? <Pill tone="ok">yes</Pill> : <span title={x.error || ""}><Pill tone={x.verified ? "err" : "muted"}>no</Pill></span>, x.marketing.join(", ") || "—"] }))} />
        )}
      </Panel>
    </div>
  );
};

export default WifiSetup;
