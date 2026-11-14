import { lazy, Suspense, useEffect, useState } from "react";
import { useDemo } from "../DemoContext";
import { Seg } from "../ui";
import { STAFF_DINER_SECTIONS } from "../workspaceNav";

// Screens that group existing modules into sections: Diners and Results.
// The section is kept in local state so the modules inside can still use the shared tab for their own tabs.

const Customers = lazy(() => import("./CustomersModule"));
const Counter = lazy(() => import("./CounterLive"));
const Capture = lazy(() => import("./CaptureLive"));
const Campaigns = lazy(() => import("./MarketingLive"));
const Analytics = lazy(() => import("./AnalyticsLive"));
const Ads = lazy(() => import("./AdsLive"));

const DINERS = [["customers", "Customers", Customers], ["counter", "Counter", Counter], ["capture", "QR & sign-ups", Capture], ["campaigns", "WhatsApp & campaigns", Campaigns]];
const RESULTS = [["analytics", "Results", Analytics], ["ads", "Ads", Ads]];

const Sectioned = ({ sections, fallback, testId }) => {
  const d = useDemo();
  const list = sections.filter(([id]) => testId !== "diners" || d.user?.role !== "staff" || STAFF_DINER_SECTIONS.includes(id));
  const pick = (t) => (list.some(([id]) => id === t) ? t : null);
  const [section, setSection] = useState(pick(d.tab) || fallback(d.user));
  useEffect(() => { const t = pick(d.tab); if (t) setSection(t); }, [d.tab]); // eslint-disable-line
  const View = list.find(([id]) => id === section)?.[2] || list[0][2];
  return (
    <div className="space-y-4" data-testid={testId}>
      <Seg options={list.map(([id, label]) => [id, label])} value={section} onChange={setSection} testId={`${testId}-section`} />
      <Suspense fallback={<div className="h-64 grid place-items-center text-sm muted">Loading…</div>}><View /></Suspense>
    </div>
  );
};

export const Diners = () => <Sectioned sections={DINERS} fallback={(u) => (u?.role === "staff" ? "counter" : "customers")} testId="diners" />;
export const Results = () => <Sectioned sections={RESULTS} fallback={() => "analytics"} testId="results" />;
