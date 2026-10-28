import { NavLink, Outlet } from "react-router-dom";
import {
  CalendarDays,
  ClipboardList,
  LineChart,
  PenLine,
  Settings,
  Star,
  Sun,
  Users,
} from "lucide-react";
import { useAuth } from "./AuthContext";

const TABS = [
  { to: "/app/today", label: "Today", icon: Sun },
  { to: "/app/onboarding", label: "Setup", icon: ClipboardList },
  { to: "/app/calendar", label: "Calendar", icon: CalendarDays },
  { to: "/app/content", label: "Content", icon: PenLine },
  { to: "/app/diners", label: "Diners", icon: Users },
  { to: "/app/reviews", label: "Reviews", icon: Star },
  { to: "/app/results", label: "Results", icon: LineChart },
  { to: "/app/settings", label: "Settings", icon: Settings },
];

export default function Shell() {
  const { account } = useAuth();
  const settings = account?.settings;
  const market = account?.market;

  return (
    <div className="product-app">
      <main className="product-main">
        <header className="product-top">
          <div>
            <p className="product-kicker">CINEX360</p>
            <h1>{account?.outlet?.name || "Your outlet"}</h1>
          </div>
          <div className="product-badges">
            <span className="pill">{settings?.mode === "advisor" ? "Advisor" : "Co-pilot"}</span>
            {settings?.paused ? <span className="pill warn">Paused</span> : null}
            <span className="pill">{market?.currency || "No currency"}</span>
          </div>
        </header>
        <Outlet />
      </main>
      <nav className="product-nav" aria-label="Main">
        {TABS.map((tab) => {
          const Icon = tab.icon;
          return (
            <NavLink key={tab.to} to={tab.to} className={({ isActive }) => (isActive ? "active" : undefined)}>
              <Icon size={18} aria-hidden="true" />
              {tab.label}
            </NavLink>
          );
        })}
      </nav>
    </div>
  );
}
