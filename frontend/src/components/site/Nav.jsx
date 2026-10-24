import { useEffect, useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import { ChevronDown, LogOut, Menu, X } from "lucide-react";
import { AnimatePresence, motion } from "framer-motion";
import { Logo } from "./primitives";
import { useAuth } from "@/auth/AuthContext";
import { PRODUCT_GROUPS, SOLUTIONS } from "@/data/site";

const LINKS = [["Solutions", "/#solutions"], ["Integrations", "/integrations"], ["Why Cinex360", "/#why"], ["Pricing", "/#pricing"], ["Resources", "/#resources"]];

export const Nav = () => {
  const [scrolled, setScrolled] = useState(false);
  const [mega, setMega] = useState(false);
  const [mobile, setMobile] = useState(false);
  const { user, logout } = useAuth();
  const loc = useLocation();

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 24);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);
  useEffect(() => { setMobile(false); setMega(false); }, [loc]);

  return (
    <header className={`fixed inset-x-0 top-0 z-50 transition-[background-color,border-color] duration-300 ${scrolled || mega || mobile ? "glass border-b border-white/[0.06]" : "bg-transparent border-b border-transparent"}`} data-testid="site-nav">
      <div className="container-x flex h-16 items-center justify-between">
        <Link to="/" aria-label="Cinex360 home" data-testid="nav-logo"><Logo /></Link>

        <nav className="hidden lg:flex items-center gap-1 text-sm" onMouseLeave={() => setMega(false)}>
          <button className={`px-3.5 py-2 rounded-full flex items-center gap-1 transition-colors hover:text-white ${mega ? "text-white" : "text-[var(--text-2)]"}`} onMouseEnter={() => setMega(true)} onClick={() => setMega((v) => !v)} aria-expanded={mega} data-testid="nav-product-btn">
            Product <ChevronDown size={14} className={`transition-transform ${mega ? "rotate-180" : ""}`} />
          </button>
          {LINKS.map(([l, href]) => (
            <HashLink key={l} to={href} className="px-3.5 py-2 rounded-full text-[var(--text-2)] hover:text-white transition-colors" data-testid={`nav-link-${l.toLowerCase().replace(/\s/g, "-")}`}>{l}</HashLink>
          ))}
          <AnimatePresence>{mega && <MegaMenu onClose={() => setMega(false)} />}</AnimatePresence>
        </nav>

        <div className="hidden lg:flex items-center gap-2">
          <Link to="/demo" className="btn-ghost btn-sm" data-testid="nav-view-demo-btn">View Demo</Link>
          {user ? (
            <>
              <button className="btn-dark btn-sm" onClick={logout} data-testid="nav-logout-btn"><LogOut size={14} /> Log out</button>
              <Link to="/" className="btn-gold btn-sm" data-testid="nav-workspace-btn">Open workspace</Link>
            </>
          ) : (
            <>
              <Link to="/login" className="btn-dark btn-sm bg-transparent hover:bg-white/5" data-testid="nav-login-btn">Log in</Link>
              <Link to="/signup" className="btn-gold btn-sm" data-testid="nav-signup-btn">Sign up</Link>
            </>
          )}
        </div>

        <button className="lg:hidden p-2 -mr-2" onClick={() => setMobile((v) => !v)} aria-label="Menu" data-testid="nav-mobile-toggle">{mobile ? <X /> : <Menu />}</button>
      </div>

      <AnimatePresence>
        {mobile && (
          <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} className="lg:hidden glass border-t border-white/[0.06] overflow-hidden" data-testid="nav-mobile-menu">
            <div className="container-x py-6 flex flex-col gap-1 max-h-[80vh] overflow-y-auto">
              <p className="eyebrow mb-2">Product</p>
              <div className="grid grid-cols-2 gap-x-4 gap-y-1 mb-5">
                {PRODUCT_GROUPS.map((g) => <Link key={g.name} to={g.items[0][1]} className="py-2 text-sm text-[var(--text-2)]">{g.name}</Link>)}
              </div>
              {LINKS.map(([l, href]) => <HashLink key={l} to={href} className="py-3 text-base border-t border-white/[0.06]">{l}</HashLink>)}
              <Link to="/demo" className="py-3 text-base border-t border-white/[0.06]" data-testid="nav-mobile-demo-link">Interactive demo</Link>
              <div className="flex flex-col gap-2 mt-4">
                {user ? (
                  <>
                    <Link to="/" className="btn-gold btn-md">Open workspace</Link>
                    <button className="btn-dark btn-md" onClick={logout} data-testid="nav-mobile-logout-btn"><LogOut size={16} /> Log out</button>
                  </>
                ) : (
                  <>
                    <Link to="/signup" className="btn-gold btn-md" data-testid="nav-mobile-signup-btn">Sign up</Link>
                    <Link to="/login" className="btn-dark btn-md" data-testid="nav-mobile-login-btn">Log in</Link>
                  </>
                )}
                <Link to="/demo" className="btn-ghost btn-md" data-testid="nav-mobile-view-demo-btn">View Demo</Link>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </header>
  );
};

export const HashLink = ({ to, children, ...rest }) => {
  const loc = useLocation();
  const [path, hash] = to.split("#");
  const onClick = (e) => {
    if (hash && (loc.pathname === path || path === "")) {
      const el = document.getElementById(hash);
      if (el) { e.preventDefault(); el.scrollIntoView({ behavior: "smooth", block: "start" }); }
    }
  };
  return <NavLink to={to} onClick={onClick} {...rest}>{children}</NavLink>;
};

// Centred with framer-motion's x rather than Tailwind's -translate-x-1/2: framer-motion
// writes its own `transform` for the y animation, which would wipe out the Tailwind one.
const MegaMenu = ({ onClose }) => (
  <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 8 }} transition={{ duration: 0.2 }} style={{ x: "-50%" }} className="absolute left-1/2 top-full w-[min(1100px,calc(100vw-48px))] pt-3" data-testid="mega-menu">
    {/* Solid background: a backdrop blur nested inside the header's own blur doesn't render */}
    <div className="bg-[var(--bg-1)] rounded-2xl border border-white/[0.08] p-8 grid grid-cols-5 gap-6 shadow-[0_30px_80px_rgba(0,0,0,0.6)]">
      {PRODUCT_GROUPS.map((g) => (
        <div key={g.name}>
          <p className="eyebrow mb-4">{g.name}</p>
          <ul className="space-y-2.5">
            {g.items.map(([label, href]) => (
              <li key={label}><Link to={href} onClick={onClose} className="text-[13px] text-[var(--text-2)] hover:text-white transition-colors" data-testid={`mega-link-${label.toLowerCase().replace(/\s/g, "-")}`}>{label}</Link></li>
            ))}
          </ul>
        </div>
      ))}
      <div className="col-span-5 mt-2 pt-6 border-t border-white/[0.06] flex items-center justify-between">
        <p className="text-sm text-[var(--text-2)]">Sell → Know → Engage → Grow. <span className="text-white">One platform for F&B.</span></p>
        <div className="flex gap-4 text-sm">
          {SOLUTIONS.slice(0, 4).map((s) => <Link key={s.id} to={s.path} onClick={onClose} className="text-[var(--text-3)] hover:text-white">{s.name}</Link>)}
          <Link to="/demo" onClick={onClose} className="text-[var(--gold)] font-semibold" data-testid="mega-demo-link">Open demo →</Link>
        </div>
      </div>
    </div>
  </motion.div>
);
