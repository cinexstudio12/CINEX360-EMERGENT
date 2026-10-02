import { createContext, useCallback, useContext, useMemo, useState } from "react";
import { ordersService } from "@/services";

const Ctx = createContext(null);

export const DemoProvider = ({ children, initialModule = "home", initialTab = null }) => {
  const [module, setModule] = useState(initialModule);
  const [tab, setTab] = useState(initialTab);
  const [outlet, setOutlet] = useState("all");
  const [range, setRange] = useState("today");
  const [orders, setOrders] = useState(() => ordersService.list("all"));
  const [aiOpen, setAiOpen] = useState(false);
  const [aiQuestion, setAiQuestion] = useState("");
  const [collapsed, setCollapsed] = useState(false);
  const [toast, setToast] = useState(null);

  const go = useCallback((m, t = null) => { setModule(m); setTab(t); setAiOpen(false); window.scrollTo({ top: 0, behavior: "smooth" }); }, []);
  const advanceOrder = useCallback((id) => setOrders((os) => os.map((o) => (o.id === id ? { ...o, status: ordersService.next(o.status) } : o))), []);
  const addOrder = useCallback((o) => setOrders((os) => [o, ...os]), []);
  const notify = useCallback((msg) => { setToast(msg); setTimeout(() => setToast(null), 2600); }, []);

  const value = useMemo(() => ({ module, tab, go, setTab, outlet, setOutlet, range, setRange, orders, advanceOrder, addOrder, aiOpen, setAiOpen, aiQuestion, setAiQuestion, collapsed, setCollapsed, toast, notify }),
    [module, tab, go, outlet, range, orders, advanceOrder, addOrder, aiOpen, aiQuestion, collapsed, toast, notify]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
};

export const useDemo = () => useContext(Ctx);
