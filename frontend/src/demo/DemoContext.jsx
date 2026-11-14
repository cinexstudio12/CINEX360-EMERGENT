import { createContext, useCallback, useContext, useMemo, useState } from "react";
import { useAuth } from "@/auth/AuthContext";
import { BUSINESS } from "@/data/demo";

const Ctx = createContext(null);

const timeGreeting = () => {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
};

export const DemoProvider = ({ children, initialModule = "home", initialTab = null, workspace = false }) => {
  const [module, setModule] = useState(initialModule);
  const [tab, setTab] = useState(initialTab);
  const [outlet, setOutlet] = useState("all");
  const [range, setRange] = useState("today");
  const [collapsed, setCollapsed] = useState(false);
  const [toast, setToast] = useState(null);
  // The workspace shows the signed-in user's own business; the demo tour always shows the fictional brand
  const { user } = useAuth() || {};
  const own = workspace && user;
  const owner = own ? user.full_name.split(" ")[0] : BUSINESS.owner;
  const ownerFull = own ? user.full_name : "Sarah Chen";
  const business = own ? user.business.name : BUSINESS.name;
  const greeting = `${timeGreeting()}, ${owner}`;

  const go = useCallback((m, t = null) => { setModule(m); setTab(t); window.scrollTo({ top: 0, behavior: "smooth" }); }, []);
  const notify = useCallback((msg) => { setToast(msg); setTimeout(() => setToast(null), 2600); }, []);

  const value = useMemo(() => ({ module, tab, go, setTab, outlet, setOutlet, range, setRange, collapsed, setCollapsed, toast, notify, user, workspace, owner, ownerFull, business, greeting }),
    [module, tab, go, outlet, range, collapsed, toast, notify, user, workspace, owner, ownerFull, business, greeting]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
};

export const useDemo = () => useContext(Ctx);
