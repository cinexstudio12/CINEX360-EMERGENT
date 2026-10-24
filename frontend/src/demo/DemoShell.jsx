import { lazy, Suspense, useEffect } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowLeft, BarChart3, Bot, Boxes, ChevronLeft, ChevronRight, ClipboardList, Home, LogOut, Megaphone, MoreHorizontal, Plug, Radar, Settings, Share2, ShoppingBag, Sparkles, Star, Target, UtensilsCrossed, Users, X } from "lucide-react";
import { Logo } from "@/components/site/primitives";
import { DemoProvider, useDemo } from "./DemoContext";
import { OUTLETS, DATE_RANGES } from "@/data/demo";
import { AiAssistant } from "./modules/AiAssistant";
import { useAuth } from "@/auth/AuthContext";
import { ComingSoon, LIVE_MODULES, WorkspaceHome, WorkspaceSettings } from "./Workspace";

export const MODULES = [
  ["home", "Home", Home], ["orders", "Orders", ClipboardList], ["pos", "POS", ShoppingBag], ["customers", "Customers", Users], ["marketing", "Marketing", Megaphone],
  ["social", "Social", Share2], ["ads", "Ads", Target], ["reviews", "Reviews", Star], ["menu", "Menu", UtensilsCrossed], ["inventory", "Inventory", Boxes],
  ["analytics", "Analytics", BarChart3], ["competitors", "Competitors", Radar], ["integrations", "Integrations", Plug], ["ai", "AI Assistant", Bot], ["settings", "Settings", Settings],
];
// Workspace sidebar: live modules first, then everything that isn't built yet
const LIVE = LIVE_MODULES.map((id) => MODULES.find((m) => m[0] === id));
const SOON = MODULES.filter(([id]) => !LIVE_MODULES.includes(id));

const VIEWS = {
  home: lazy(() => import("./modules/HomeModule")), orders: lazy(() => import("./modules/OrdersModule")), pos: lazy(() => import("./modules/PosModule")),
  customers: lazy(() => import("./modules/CustomersModule")), marketing: lazy(() => import("./modules/MarketingModule")), social: lazy(() => import("./modules/SocialModule")),
  ads: lazy(() => import("./modules/AdsModule")), reviews: lazy(() => import("./modules/ReviewsModule")), menu: lazy(() => import("./modules/MenuModule")),
  inventory: lazy(() => import("./modules/InventoryModule")), analytics: lazy(() => import("./modules/AnalyticsModule")), competitors: lazy(() => import("./modules/CompetitorsModule")),
  integrations: lazy(() => import("./modules/IntegrationsModule")), ai: lazy(() => import("./modules/AiModule")), settings: lazy(() => import("./modules/SettingsModule")),
};
const WORKSPACE_VIEWS = { home: WorkspaceHome, settings: WorkspaceSettings, customers: VIEWS.customers, pos: VIEWS.pos };

// workspace=true: the signed-in user's own business, real data only.
// workspace=false: the demo tour with the fictional, fully populated sample restaurant.
export const DemoShell = ({ initialModule, initialTab, embedded = false, workspace = false }) => (
  <DemoProvider initialModule={initialModule} initialTab={initialTab} workspace={workspace}>
    <Shell embedded={embedded} />
  </DemoProvider>
);

const Shell = ({ embedded }) => {
  const d = useDemo();
  const label = MODULES.find((m) => m[0] === d.module)?.[1] || "Home";
  let content;
  if (!d.workspace) {
    const View = VIEWS[d.module] || VIEWS.home;
    content = <View />;
  } else if (WORKSPACE_VIEWS[d.module]) {
    const View = WORKSPACE_VIEWS[d.module];
    content = <View />;
  } else {
    content = MODULES.some((m) => m[0] === d.module) ? <ComingSoon id={d.module} label={label} /> : <WorkspaceHome />;
  }
  useEffect(() => { if (window.innerWidth < 1280) d.setCollapsed(true); }, []); // eslint-disable-line

  const navButton = ([id, label, Icon], soon = false) => {
    const on = d.module === id;
    return (
      <button key={id} onClick={() => d.go(id)} title={soon ? `${label} (coming soon)` : label} className={`w-full flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${on ? "bg-white/[0.06] text-white" : soon ? "text-[var(--text-3)] hover:text-[var(--text-2)] hover:bg-white/[0.03]" : "text-[var(--text-2)] hover:text-white hover:bg-white/[0.03]"} ${d.collapsed ? "justify-center" : ""}`} data-testid={`sidebar-${id}`}>
        <Icon size={17} className={on ? "text-[var(--gold)]" : ""} />{!d.collapsed && <span>{label}</span>}
      </button>
    );
  };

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
              {LIVE.map((m) => navButton(m))}
              {!d.collapsed ? <p className="px-3 pt-5 pb-1 text-[10px] uppercase tracking-wider muted">Coming soon</p> : <div className="my-3 border-t border-white/[0.06]" />}
              {SOON.map((m) => navButton(m, true))}
            </>
          ) : MODULES.map((m) => navButton(m))}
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
              <motion.div key={d.module} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.25 }}>{content}</motion.div>
            </AnimatePresence>
          </Suspense>
        </main>
        <BottomNav />
      </div>

      {!d.workspace && (
        <>
          <button onClick={() => d.setAiOpen(true)} className={`${embedded ? "absolute" : "fixed"} bottom-20 md:bottom-6 right-4 md:right-6 z-40 btn-gold h-11 pl-4 pr-5 text-sm shadow-[0_10px_40px_rgba(212,175,55,0.3)]`} data-testid="ask-cinex-ai-btn"><Sparkles size={16} /> Ask Cinex AI</button>
          <AiAssistant embedded={embedded} />
        </>
      )}
      <AnimatePresence>{d.toast && <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className={`${embedded ? "absolute" : "fixed"} bottom-20 md:bottom-6 left-1/2 -translate-x-1/2 z-50 rounded-full bg-white text-black text-sm font-medium px-5 py-2.5 shadow-xl`} data-testid="demo-toast">{d.toast}</motion.div>}</AnimatePresence>
    </div>
  );
};

const TopBar = ({ embedded, label }) => {
  const d = useDemo();
  const { logout } = useAuth();
  const nav = useNavigate();
  const onLogout = async () => { await logout(); nav("/", { replace: true }); };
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
        {!embedded && (d.workspace
          ? <button onClick={onLogout} className="btn-ghost btn-sm" data-testid="workspace-logout-btn"><LogOut size={14} /> Log out</button>
          : d.user
            ? <Link to="/" className="btn-ghost btn-sm" data-testid="demo-back-to-workspace"><ArrowLeft size={14} /> Back to my workspace</Link>
            : <Link to="/" className="hidden sm:inline-flex btn-ghost btn-sm" data-testid="demo-exit-link"><X size={14} /> Exit demo</Link>)}
      </div>
    </header>
  );
};

const BOTTOM_DEMO = ["home", "orders", "marketing", "analytics"];
const BottomNav = () => {
  const d = useDemo();
  const ids = d.workspace ? LIVE_MODULES : BOTTOM_DEMO;
  const bottom = ids.map((id) => MODULES.find((m) => m[0] === id));
  return (
    <>
      <nav className="md:hidden fixed bottom-0 inset-x-0 z-40 glass border-t border-white/[0.08] grid grid-cols-5" data-testid="demo-bottom-nav">
        {bottom.map(([id, label, Icon]) => (
          <button key={id} onClick={() => d.go(id)} className={`flex flex-col items-center gap-1 py-2.5 text-[10px] ${d.module === id ? "text-[var(--gold)]" : "text-[var(--text-3)]"}`} data-testid={`bottom-nav-${id}`}><Icon size={20} />{label}</button>
        ))}
        <button onClick={() => d.setTab(d.tab === "__more" ? null : "__more")} className={`flex flex-col items-center gap-1 py-2.5 text-[10px] ${d.tab === "__more" ? "text-[var(--gold)]" : "text-[var(--text-3)]"}`} data-testid="bottom-nav-more"><MoreHorizontal size={20} />More</button>
      </nav>
      <AnimatePresence>
        {d.tab === "__more" && (
          <motion.div initial={{ opacity: 0, y: 30 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 30 }} className="md:hidden fixed bottom-16 inset-x-3 z-40 card-2 p-3 grid grid-cols-3 gap-2" data-testid="bottom-nav-more-sheet">
            {d.workspace && <p className="col-span-3 text-[10px] uppercase tracking-wider muted px-1">Coming soon</p>}
            {MODULES.filter(([id]) => !ids.includes(id)).map(([id, label, Icon]) => (
              <button key={id} onClick={() => d.go(id)} className="flex flex-col items-center gap-1.5 rounded-xl py-3 text-[11px] text-[var(--text-2)] hover:bg-white/5"><Icon size={18} />{label}</button>
            ))}
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
};
