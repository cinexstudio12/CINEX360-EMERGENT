import { Link } from "react-router-dom";
import { LogoLockup } from "./primitives";
import { useLead } from "./LeadModal";
import { HashLink } from "./Nav";

const COLS = [
  { title: "Product", links: [["POS", "/pos"], ["Orders", "/orders"], ["CRM", "/crm"], ["Marketing", "/marketing"], ["Analytics", "/analytics"], ["AI", "/ai"], ["Delivery", "/delivery"], ["Inventory", "/inventory"]] },
  { title: "Solutions", links: [["Restaurants", "/restaurants"], ["Cafés", "/cafes"], ["Cloud Kitchens", "/cloud-kitchens"], ["Multi-outlet", "/multi-outlet"]] },
  { title: "Integrations", links: [["Integration Center", "/integrations"], ["Delivery platforms", "/delivery"], ["Advertising", "/ads"], ["Reviews", "/reviews"]] },
  { title: "Resources", links: [["Guides", "/#resources"], ["Blog", "/#resources"], ["Help", "/#resources"], ["Interactive demo", "/demo"]] },
];

export const Footer = () => {
  const { open } = useLead();
  return (
    <footer className="border-t border-white/[0.06] bg-[var(--bg)]" data-testid="site-footer">
      <div className="container-x py-16 sm:py-20 grid gap-12 lg:grid-cols-[1.4fr_repeat(4,1fr)_1fr]">
        <div>
          <LogoLockup className="w-48 rounded-lg" />
          <p className="mt-5 text-sm text-[var(--text-2)] max-w-xs leading-relaxed">The growth operating system for F&B. Sell, know, engage and grow from one place.</p>
          <p className="mt-6 tag-demo">Prototype · Demo data</p>
        </div>
        {COLS.map((c) => (
          <div key={c.title}>
            <p className="text-xs font-semibold uppercase tracking-[0.18em] text-white mb-4">{c.title}</p>
            <ul className="space-y-2.5">{c.links.map(([l, h]) => <li key={l}><HashLink to={h} className="text-sm text-[var(--text-3)] hover:text-white transition-colors">{l}</HashLink></li>)}</ul>
          </div>
        ))}
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-white mb-4">Company</p>
          <ul className="space-y-2.5 text-sm text-[var(--text-3)]">
            <li><button onClick={() => open("sales")} className="hover:text-white" data-testid="footer-contact-btn">Contact</button></li>
            <li><button onClick={() => open("early_access")} className="hover:text-white">Early access</button></li>
            <li><Link to="/app/login" className="hover:text-white">Owner app</Link></li>
            <li><Link to="/legal/privacy" className="hover:text-white">Privacy</Link></li>
            <li><Link to="/legal/terms" className="hover:text-white">Terms</Link></li>
            <li><Link to="/legal/security" className="hover:text-white">Security</Link></li>
          </ul>
        </div>
      </div>
      <div className="container-x py-6 border-t border-white/[0.06] flex flex-col sm:flex-row gap-4 items-center justify-between text-xs muted">
        <p>© {new Date().getFullYear()} Cinex360. Brand names shown belong to their owners; no partnership implied.</p>
        <div className="flex gap-5">
          {["LinkedIn", "Instagram", "YouTube"].map((s) => <a key={s} href={`https://${s.toLowerCase()}.com`} target="_blank" rel="noreferrer" className="hover:text-white transition-colors" data-testid={`footer-social-${s.toLowerCase()}`}>{s}</a>)}
        </div>
      </div>
    </footer>
  );
};
