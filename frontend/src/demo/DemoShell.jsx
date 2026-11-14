import { lazy, Suspense, useEffect } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowLeft, BarChart3, Boxes, CalendarDays, ChevronLeft, ChevronRight, Home, Image, LogOut, Megaphone, MoreHorizontal, Plug,
  Settings, ShoppingBag, Star, Sun, Target, Users, X,
} from "lucide-react";
import { Logo } from "@/components/site/primitives";
import { DemoProvider, useDemo } from "./DemoContext";
import { OUTLETS, DATE_RANGES } from "@/data/demo";
import { useAuth } from "@/auth/AuthContext";
import { ConfirmEmailFirst, VerifyBanner, WorkspaceSettings } from "./Workspace";
import NotificationsBell from "./NotificationsBell";
import { labelOf, resolveModule, WORKSPACE_MORE, WORKSPACE_NAV, workspaceAllowed } from "./workspaceNav";

// --- Demo tour (sample restaurant) ----------------------------------------------------------------

export const MODULES = [
  ["home", "Home", Home], ["pos", "POS", ShoppingBag], ["customers", "Customers", Users], ["marketing", "Marketing", Megaphone],
  ["ads", "Ads", Target], ["analytics", "Analytics", BarChart3], ["integrations", "Integrations", Plug], ["settings", "Settings", Settings],
];
const VIEWS = {
  home: lazy(() => import("./modules/HomeModule")), pos: lazy(() => import("./modules/PosModule")),
  customers: lazy(() => import("./modules/CustomersModule")), marketing: lazy(() => import("./modules/MarketingModule")),
  ads: lazy(() => import("./modules/AdsModule")), analytics: lazy(() => import("./modules/AnalyticsModule")),
  integrations: lazy(() => import("./modules/IntegrationsModule")), settings: lazy(() => import("./modules/SettingsModule")),
};

// --- Workspace (the signed-in restaurant, real data only) ------------------------------------------

const ICONS = {
  today: Sun, calendar: CalendarDays, content: Image, diners: Users, reviews: Star, results: BarChart3, settings: Settings,
  pos: ShoppingBag, inventory: Boxes, integrations: Plug,
};
const sections = (name) => lazy(() => import("./modules/Sections").then((m) => ({ default: m[name] })));
const WORKSPACE_VIEWS = {
  today: lazy(() => import("./modules/TodayLive")), calendar: lazy(() => import("./modules/CalendarLive")),
  content: lazy(() => import("./modules/ContentLive")), diners: sections("Diners"), reviews: lazy(() => import("./modules/ReviewsLive")),
  results: sections("Results"), settings: WorkspaceSettings, pos: VIEWS.pos, inventory: lazy(() => import("./modules/InventoryLive")),
  integrations: lazy(() => import("./modules/IntegrationsLive")), onboarding: lazy(() => import("./modules/OnboardingLive")),
};
const withIcon = ([id, label]) => [id, label, ICONS[id]];

// workspace=true: the signed-in user's own business, real data only.
// workspace=false: the demo tour with the fictional, fully populated sample restaurant.
export const DemoShell = ({ initialModule, initialTab, embedded = false, workspace = false }) => (
  <DemoProvider initialModule={initialModule} initialTab={initialTab} workspace={workspace}>
    <Shell embedded={embedded} />
  </DemoProvider>
);

const Shell = ({ embedded }) => {
  const d = useDemo();
  // Older names (home, counter, capture...) and screens staff can't use go to their new place
  const [wsModule, wsTab] = d.workspace ? resolveModule(d.module, d.tab === "__more" ? null : d.tab, d.user) : [d.module, d.tab];
  useEffect(() => {
    if (d.workspace && wsModule !== d.module) d.go(wsModule, wsTab);
  }, [d.workspace, d.module, wsModule, wsTab]); // eslint-disable-line
  useEffect(() => { if (window.innerWidth < 1280) d.setCollapsed(true); }, []); // eslint-disable-line

  let content, label;
  if (!d.workspace) {
    label = MODULES.find((m) => m[0] === d.module)?.[1] || "Home";
    const View = VIEWS[d.module] || VIEWS.home;
    content = <View />;
  } else {
    label = labelOf(wsModule);
    const View = WORKSPACE_VIEWS[wsModule];
    content = d.user?.verification_required && wsModule !== "settings" ? <ConfirmEmailFirst /> : <View />;
  }

  const navButton = ([id, label, Icon]) => {
    const on = (d.workspace ? wsModule : d.module) === id;
    return (
      <button key={id} onClick={() => d.go(id)} title={label} className={`w-full flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${on ? "bg-white/[0.06] text-white" : "text-[var(--text-2)] hover:text-white hover:bg-white/[0.03]"} ${d.collapsed ? "justify-center" : ""}`} data-testid={`sidebar-${id}`}>
        <Icon size={17} className={on ? "text-[var(--gold)]" : ""} />{!d.collapsed && <span>{label}</span>}
      </button>
    );
  };
  const mainNav = WORKSPACE_NAV.filter(([id]) => workspaceAllowed(d.user, id)).map(withIcon);
  const moreNav = WORKSPACE_MORE.filter(([id]) => workspaceAllowed(d.user, id)).map(withIcon);

  return (
    <div className={`flex bg-[var(--bg)] text-white ${embedded ? "min-h-[720px] rounded-2xl overflow-hidden border border-white/[0.08]" : "min-h-screen"}`} data-testid="demo-shell">
      <aside className={`hidden md:flex flex-col border-r border-white/[0.06] bg-[var(--bg-1)] transition-[width] duration-300 ${d.collapsed ? "w-[68px]" : "w-[224px]"} ${embedded ? "" : "sticky top-0 h-screen"}`} data-testid="demo-sidebar">
        <div className={`flex items-center h-16 px-4 ${d.collapsed ? "justify-center" : "justify-between"}`}>
          {!d.collapsed && (embedded ? <Logo size={22} /> : <Link to="/" data-testid="demo-logo-link"><Logo size={22} /></Link>)}
          <button onClick={() => d.setCollapsed(!d.collapsed)} className="p-1.5 rounded-lg hover:bg-white/5 text-[var(--text-3)]" aria-label="Toggle sidebar" data-testid="sidebar-toggle">{d.collapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}</button>
        </div>
        <nav className="flex-1 overflow-y-auto px-2.5 py-2 space-y-0.5">
          {d.workspace ? (
            <>
              {mainNav.map(navButton)}
              {moreNav.length > 0 && (!d.collapsed ? <p className="px-3 pt-5 pb-1 text-[10px] uppercase tracking-wider muted">More tools</p> : <div className="my-3 border-t border-white/[0.06]" />)}
              {moreNav.map(navButton)}
            </>
          ) : MODULES.map(navButton)}
        </nav>
        {!d.collapsed && (
          <div className="p-4 border-t border-white/[0.06]">
            {d.workspace
              ? <p className="text-xs font-semibold truncate" data-testid="sidebar-business">{d.business}</p>
              : <p className="tag-demo">Demo data · Simulation</p>}
          </div>
        )}
      </aside>

      <div className="flex-1 min-w-0 flex flex-col">
        <TopBar embedded={embedded} label={label} />
        <main className="flex-1 p-4 sm:p-6 lg:p-8 pb-24 md:pb-8 max-w-[1400px] w-full mx-auto">
          <Suspense fallback={<div className="h-64 grid place-items-center text-sm muted">Loading…</div>}>
            <AnimatePresence mode="wait">
              <motion.div key={d.workspace ? wsModule : d.module} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.25 }}>{d.workspace && <VerifyBanner />}{content}</motion.div>
            </AnimatePresence>
          </Suspense>
        </main>
        <BottomNav mainNav={mainNav} moreNav={moreNav} current={d.workspace ? wsModule : d.module} />
      </div>

      <AnimatePresence>{d.toast && <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className={`${embedded ? "absolute" : "fixed"} bottom-20 md:bottom-6 left-1/2 -translate-x-1/2 z-50 rounded-full bg-white text-black text-sm font-medium px-5 py-2.5 shadow-xl`} data-testid="demo-toast">{d.toast}</motion.div>}</AnimatePresence>
    </div>
  );
};

const TopBar = ({ embedded, label }) => {
  const d = useDemo();
  const { logout } = useAuth();
  const nav = useNavigate();
  const onLogout = async () => { await logout(); nav("/", { replace: true }); };
  const manager = ["owner", "manager"].includes(d.user?.role);
  return (
    <header className="sticky top-0 z-30 glass border-b border-white/[0.06]" data-testid="demo-topbar">
      <div className="flex flex-wrap items-center gap-3 px-4 sm:px-6 lg:px-8 h-auto min-h-16 py-3">
        <div className="md:hidden mr-auto">{embedded ? <Logo size={20} /> : <Link to="/"><Logo size={20} /></Link>}</div>
        <div className="hidden md:block mr-auto">
          <p className="text-[11px] muted">{d.workspace ? label : `Demo tour · ${label}`}</p>
          <p className="text-sm font-semibold" data-testid="demo-greeting">{d.greeting}</p>
        </div>
        {!d.workspace && (
          <>
            <select value={d.outlet} onChange={(e) => d.setOutlet(e.target.value)} className="input h-9 w-auto text-xs appearance-none pr-8 bg-[var(--bg-2)]" aria-label="Outlet" data-testid="outlet-selector">
              {OUTLETS.map((o) => <option key={o.id} value={o.id} className="bg-[#111]">{o.name}</option>)}
            </select>
            <select value={d.range} onChange={(e) => d.setRange(e.target.value)} className="input h-9 w-auto text-xs appearance-none pr-8 bg-[var(--bg-2)]" aria-label="Date range" data-testid="date-selector">
              {DATE_RANGES.map((r) => <option key={r.id} value={r.id} className="bg-[#111]">{r.label}</option>)}
            </select>
          </>
        )}
        {d.workspace && manager && !d.user?.verification_required && <NotificationsBell />}
        {!embedded && (d.workspace
          ? <button onClick={onLogout} className="btn-ghost btn-sm" data-testid="workspace-logout-btn"><LogOut size={14} /> Log out</button>
          : d.user
            ? <Link to="/" className="btn-ghost btn-sm" data-testid="demo-back-to-workspace"><ArrowLeft size={14} /> Back to my workspace</Link>
            : <Link to="/" className="hidden sm:inline-flex btn-ghost btn-sm" data-testid="demo-exit-link"><X size={14} /> Exit demo</Link>)}
      </div>
    </header>
  );
};

const BOTTOM_DEMO = ["home", "customers", "marketing", "analytics"];
const BottomNav = ({ mainNav, moreNav, current }) => {
  const d = useDemo();
  const bottom = d.workspace ? mainNav.slice(0, 4) : BOTTOM_DEMO.map((id) => MODULES.find((m) => m[0] === id));
  const more = d.workspace ? [...mainNav.slice(4), ...moreNav] : MODULES.filter(([id]) => !BOTTOM_DEMO.includes(id));
  return (
    <>
      <nav className="md:hidden fixed bottom-0 inset-x-0 z-40 glass border-t border-white/[0.08] grid grid-cols-5" data-testid="demo-bottom-nav">
        {bottom.map(([id, label, Icon]) => (
          <button key={id} onClick={() => d.go(id)} className={`flex flex-col items-center gap-1 py-2.5 text-[10px] ${current === id ? "text-[var(--gold)]" : "text-[var(--text-3)]"}`} data-testid={`bottom-nav-${id}`}><Icon size={20} />{label}</button>
        ))}
        {more.length > 0 && <button onClick={() => d.setTab(d.tab === "__more" ? null : "__more")} className={`flex flex-col items-center gap-1 py-2.5 text-[10px] ${d.tab === "__more" ? "text-[var(--gold)]" : "text-[var(--text-3)]"}`} data-testid="bottom-nav-more"><MoreHorizontal size={20} />More</button>}
      </nav>
      <AnimatePresence>
        {d.tab === "__more" && (
          <motion.div initial={{ opacity: 0, y: 30 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 30 }} className="md:hidden fixed bottom-16 inset-x-3 z-40 card-2 p-3 grid grid-cols-3 gap-2" data-testid="bottom-nav-more-sheet">
            {more.map(([id, label, Icon]) => (
              <button key={id} onClick={() => d.go(id)} className="flex flex-col items-center gap-1.5 rounded-xl py-3 text-[11px] text-[var(--text-2)] hover:bg-white/5" data-testid={`more-${id}`}><Icon size={18} />{label}</button>
            ))}
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
};
