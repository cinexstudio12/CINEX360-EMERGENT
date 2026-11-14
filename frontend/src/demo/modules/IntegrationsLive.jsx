import { useEffect, useState } from "react";
import { ArrowRight, Mail, MessageCircle, Plug, ShoppingBag, Smartphone, Target, Wifi } from "lucide-react";
import { useDemo } from "../DemoContext";
import { Empty, Pill } from "../ui";
import { api } from "@/lib/api";

// What's connected: messaging, POS imports, WiFi and ads, with a link to set each one up.

const Card = ({ icon: Icon, title, live, status, text, action, testId }) => (
  <div className="card p-5 flex flex-col" data-testid={testId}>
    <div className="flex items-center justify-between gap-3">
      <p className="font-semibold text-sm flex items-center gap-2"><Icon size={16} className="text-[var(--gold)]" />{title}</p>
      <Pill tone={live ? "ok" : "muted"}>{status}</Pill>
    </div>
    <p className="text-xs muted mt-2 flex-1 leading-relaxed">{text}</p>
    {action}
  </div>
);

const IntegrationsLive = () => {
  const d = useDemo();
  const [s, setS] = useState(null);
  useEffect(() => { api.get("/integrations/status").then((r) => setS(r.data)).catch(() => setS(false)); }, []);
  if (s === null) return <Empty text="Loading…" />;
  if (s === false) return <Empty text="Couldn't load integrations." />;
  const go = (m, t, label) => <button className="btn-ghost btn-sm mt-4 self-start" onClick={() => d.go(m, t)}>{label} <ArrowRight size={13} /></button>;
  const m = s.messaging;
  const sources = s.pos.sources;
  return (
    <div className="space-y-6" data-testid="integrations-live">
      <div><h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Integrations</h1><p className="text-sm muted mt-1">What Cinex360 is connected to.</p></div>
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
        <Card icon={MessageCircle} title="WhatsApp" live={m.whatsapp.live} status={m.whatsapp.live ? "Connected" : "Not connected yet"} testId="int-whatsapp"
              text={m.whatsapp.live ? `Messages go out through the WhatsApp Business Platform.${m.whatsapp.webhook_connected ? " Customers can opt in by messaging your number." : ""}`
                : "Vouchers and campaigns are recorded in the message log but not sent until your WhatsApp Business number is connected (Cinex360 sets this up with you)."}
              action={go("capture", "settings", "WhatsApp opt-in settings")} />
        <Card icon={Smartphone} title="SMS" live={m.sms.live} status={m.sms.live ? "Connected" : "Not connected yet"} testId="int-sms"
              text={m.sms.live ? "SMS messages and WiFi codes are sent." : "SMS messages and WiFi codes are recorded but not sent yet."} />
        <Card icon={Mail} title="Email" live={m.email.live} status={m.email.live ? "Connected" : "Off"} testId="int-email"
              text="Vouchers, campaigns, WiFi codes and the monthly report by email. Every marketing email has an unsubscribe link." />
        <Card icon={ShoppingBag} title="POS sales" live={sources.some((x) => x.enabled)} status={sources.length ? `${sources.length} automatic import${sources.length > 1 ? "s" : ""}` : "Manual uploads"} testId="int-pos"
              text={sources.length ? sources.map((x) => `${x.name}${x.last_status ? ` (${x.last_status.replace("_", " ")})` : ""}`).join(", ") : "Upload exports or photos by hand, or set up a daily link, emailed reports or Square."}
              action={go("pos", "auto", "Automatic imports")} />
        <Card icon={Wifi} title="Guest WiFi" live={s.wifi.enabled} status={s.wifi.enabled ? `On (${s.wifi.brand})` : "Off"} testId="int-wifi"
              text="Guests sign in to your WiFi with their number or email, with optional marketing consent." action={go("capture", "wifi", "WiFi setup")} />
        <Card icon={Target} title="Meta and Google Ads" live={false} status="CSV import" testId="int-ads"
              text="Import ad spend exports to see the cost of each new customer. Direct connections to the ad accounts are planned."
              action={go("ads", null, "Ads")} />
      </div>
      <p className="text-xs muted flex items-center gap-2"><Plug size={13} /> Daily jobs (automatic campaigns, imports, monthly reports): {s.scheduler.in_process || s.scheduler.external_trigger ? "running" : "not running"}.</p>
    </div>
  );
};

export default IntegrationsLive;
