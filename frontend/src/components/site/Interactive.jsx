import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, ChevronDown } from "lucide-react";
import { Reveal, SectionHead } from "./primitives";
import { useLead } from "./LeadModal";
import { SOLUTIONS } from "@/data/site";
import { analyticsService, fmt } from "@/services";

const TOUR = [
  { k: "Orders", title: "Every order. One screen.", body: "Dine-in, QR, website and every delivery platform arrive in one queue with one workflow.", rows: [["GrabFood #GF-2381", "2× Truffle Burger", "S$34.80", "New"], ["Dine-in T4", "Ribeye, Caesar", "S$67.60", "New"], ["Website #WB-0912", "2× Truffle Pasta", "S$55.70", "Preparing"], ["QR T2", "Wings, 2 drinks", "S$25.30", "Ready"]], module: "orders" },
  { k: "Customers", title: "Know who your best customers are.", body: "Every order builds a profile: visits, spend, favourites and the segment they belong to.", rows: [["Sarah Lim", "VIP · 18 visits", "S$846", "4 days ago"], ["Marcus Tan", "High Spender · 31 visits", "S$1,240", "Yesterday"], ["Daniel Wong", "At Risk · 9 visits", "S$318", "38 days ago"], ["Aisha Rahman", "New · 1 visit", "S$26", "Today"]], module: "customers" },
  { k: "Marketing", title: "Turn customer data into your next sale.", body: "Pick a segment, pick an offer, pick a channel. Then see the revenue each campaign created.", rows: [["20% Comeback Offer", "Inactive 30+ days · WhatsApp", "S$3,920", "Live"], ["Weekend Brunch", "Regulars · Email", "S$6,480", "Live"], ["VIP Tasting Night", "VIP · WhatsApp", "S$4,120", "Done"], ["Birthday Treat", "Birthday month", "S$2,340", "Scheduled"]], module: "marketing" },
  { k: "Operations", title: "Orders reduce stock automatically.", body: "Inventory, staff, tables and outlets stay in sync with sales — with alerts before problems hit service.", rows: [["Brioche buns", "70 / day", "0 left", "Out of stock"], ["Wagyu patties", "38 / day", "42 pcs", "Low"], ["Avocado", "3 kg / day", "18 kg", "High waste"], ["Oat milk", "9 L / day", "26 L", "OK"]], module: "inventory" },
  { k: "Growth", title: "Data → Action.", body: "Cinex360 tells you what to do today, estimates what it's worth and lets you launch it in one click.", rows: [["Bring back 126 customers", "Inactive 30 days", "S$2,800", "Campaign"], ["Promote Truffle Pasta", "74% margin, low visibility", "S$1,900", "Promotion"], ["Reduce avocado waste", "Excess inventory", "S$340", "Inventory"], ["Weekday 2–5 PM", "Below weekly average", "S$1,500", "Offer"]], module: "home" },
];

export const ProductTour = () => {
  const [i, setI] = useState(0);
  const t = TOUR[i];
  return (
    <section className="section" id="tour" data-testid="tour-section">
      <div className="container-x">
        <SectionHead eyebrow="Product tour" title="See Cinex360 in 60 seconds." align="center" />
        <Reveal className="mt-12 flex justify-center">
          <div className="inline-flex flex-wrap justify-center gap-1 p-1 rounded-full border border-white/10 bg-white/[0.02]" role="tablist">
            {TOUR.map((x, idx) => (
              <button key={x.k} role="tab" aria-selected={idx === i} onClick={() => setI(idx)} className={`relative px-4 sm:px-5 py-2 rounded-full text-sm font-medium transition-colors ${idx === i ? "text-black" : "text-[var(--text-2)] hover:text-white"}`} data-testid={`tour-tab-${x.k.toLowerCase()}`}>
                {idx === i && <motion.span layoutId="tour-pill" className="absolute inset-0 rounded-full bg-[var(--gold)]" transition={{ type: "spring", stiffness: 350, damping: 30 }} />}
                <span className="relative"><span className="muted mr-1.5 num">{idx + 1}</span>{x.k}</span>
              </button>
            ))}
          </div>
        </Reveal>
        <Reveal delay={0.1} className="mt-10 card-2 p-6 sm:p-10 grid lg:grid-cols-[1fr_1.4fr] gap-8 lg:gap-14 items-center min-h-[420px]">
          <AnimatePresence mode="wait">
            <motion.div key={t.k} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -12 }} transition={{ duration: 0.35 }}>
              <p className="eyebrow">{t.k}</p>
              <h3 className="h3 mt-4">{t.title}</h3>
              <p className="lead mt-4">{t.body}</p>
              <Link to={`/demo?m=${t.module}`} className="btn-ghost btn-md mt-8" data-testid="tour-open-demo-btn">Open in demo <ArrowRight size={16} /></Link>
            </motion.div>
          </AnimatePresence>
          <AnimatePresence mode="wait">
            <motion.div key={t.k + "-mock"} initial={{ opacity: 0, scale: 0.98 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.98 }} transition={{ duration: 0.35 }} className="card p-4 sm:p-5">
              <div className="flex items-center justify-between mb-4"><p className="text-sm font-semibold">{t.k}</p><span className="tag-demo">Demo data</span></div>
              <div className="divide-y divide-white/[0.06]">
                {t.rows.map((r, idx) => (
                  <motion.div key={r[0]} initial={{ opacity: 0, x: 10 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.1 + idx * 0.07 }} className="grid grid-cols-[1.3fr_1fr_auto_auto] gap-3 py-3 text-sm items-center">
                    <span className="truncate font-medium">{r[0]}</span><span className="truncate text-[var(--text-3)] text-xs">{r[1]}</span><span className="num font-semibold">{r[2]}</span>
                    <span className={`text-[10px] uppercase tracking-wider px-2 py-1 rounded-full border ${/new|live|out/i.test(r[3]) ? "border-[var(--line-gold)] text-[var(--gold-2)]" : "border-white/10 text-[var(--text-3)]"}`}>{r[3]}</span>
                  </motion.div>
                ))}
              </div>
            </motion.div>
          </AnimatePresence>
        </Reveal>
      </div>
    </section>
  );
};

export const ActionCenter = () => {
  const actions = analyticsService.actions().slice(0, 3);
  return (
    <section className="section bg-[var(--bg-1)] border-y border-white/[0.06]" data-testid="action-center-section">
      <div className="container-x grid lg:grid-cols-[1fr_1.3fr] gap-12 lg:gap-20 items-start">
        <div className="lg:sticky lg:top-28">
          <SectionHead eyebrow="Daily Action Center" title={<>What should I do <span className="gold-text">today?</span></>} lead="Instead of making you analyse dozens of charts, Cinex360 gives you 3–5 actions that matter — with the estimated value behind each." />
          <Reveal delay={0.15}><p className="mt-8 text-sm muted">Data → Action. Every morning.</p></Reveal>
        </div>
        <div className="space-y-4">
          {actions.map((a, i) => (
            <Reveal key={a.id} delay={i * 0.08} className="card p-6 sm:p-8 flex flex-col sm:flex-row sm:items-center gap-6 hover:border-[var(--line-gold)] transition-colors">
              <span className="text-3xl font-extrabold text-[var(--gold)] num w-10 shrink-0">{i + 1}</span>
              <div className="flex-1">
                <h3 className="text-xl font-bold">{a.title}</h3>
                <p className="mt-2 text-sm text-[var(--text-2)]">{a.body}</p>
                <p className="mt-3 text-xs muted">{a.metric}: <span className="text-white font-semibold num">{a.value}</span></p>
              </div>
              <Link to={`/demo?m=${a.target}`} className="btn-ghost btn-sm shrink-0" data-testid={`action-cta-${a.id}`}>{a.cta}</Link>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
};

export const OpportunityCenter = () => {
  const opps = analyticsService.opportunities();
  const total = opps.reduce((s, o) => s + o.value, 0);
  return (
    <section className="section" data-testid="opportunity-section">
      <div className="container-x">
        <SectionHead eyebrow="Revenue Opportunity Center" title="See where your next revenue can come from." lead="Cinex360 scans customers, menu, delivery, ads, loyalty and hours to estimate where growth is hiding." />
        <div className="mt-14 grid lg:grid-cols-[1fr_2fr] gap-6">
          <Reveal className="card-2 p-8 border-[var(--line-gold)] flex flex-col justify-between">
            <div><p className="eyebrow">Estimated Opportunity</p><p className="mt-6 text-5xl sm:text-6xl font-extrabold tracking-tight num">{fmt.money(total)}</p><p className="mt-2 text-sm text-[var(--text-2)]">per month</p></div>
            <p className="mt-10 text-xs muted leading-relaxed">Simulated estimate based on demo data and assumptions. Not guaranteed revenue.</p>
          </Reveal>
          <div className="grid sm:grid-cols-2 gap-3">
            {opps.map((o, i) => (
              <Reveal key={o.name} delay={i * 0.05} className="card p-5 flex items-center justify-between gap-4 hover:border-white/20 transition-colors">
                <div><p className="font-semibold text-sm">{o.name}</p><p className="text-xs muted mt-1">{o.note}</p></div>
                <p className="num font-bold text-[var(--gold-2)] shrink-0">{fmt.money(o.value)}</p>
              </Reveal>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
};

export const Solutions = () => {
  const [id, setId] = useState("restaurant");
  const s = SOLUTIONS.find((x) => x.id === id);
  return (
    <section className="section bg-[var(--bg-1)] border-y border-white/[0.06]" id="solutions" data-testid="solutions-section">
      <div className="container-x">
        <SectionHead eyebrow="Solutions" title="Built for your kind of F&B business." lead="Pick your business type. Cinex360 adapts what it recommends." />
        <div className="mt-12 grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2">
          {SOLUTIONS.map((x) => (
            <button key={x.id} onClick={() => setId(x.id)} className={`h-16 rounded-xl border text-sm font-medium transition-colors ${x.id === id ? "border-[var(--gold)] bg-[var(--gold)]/10 text-white" : "border-white/10 text-[var(--text-2)] hover:border-white/25"}`} data-testid={`solution-${x.id}`}>{x.name}</button>
          ))}
        </div>
        <AnimatePresence mode="wait">
          <motion.div key={id} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -10 }} transition={{ duration: 0.3 }} className="mt-8 card-2 p-8 sm:p-10 grid md:grid-cols-[1fr_1.4fr] gap-8 items-center" data-testid="solution-detail">
            <div><p className="eyebrow">{s.name}</p><h3 className="h3 mt-4">{s.line}</h3><Link to={s.path} className="btn-ghost btn-md mt-8" data-testid="solution-learn-more">Learn more <ArrowRight size={16} /></Link></div>
            <div className="flex flex-wrap gap-2">{s.caps.map((c, i) => <motion.span key={c} initial={{ opacity: 0, scale: 0.9 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: i * 0.05 }} className="px-4 py-2.5 rounded-full border border-[var(--line-gold)] text-sm">{c}</motion.span>)}</div>
          </motion.div>
        </AnimatePresence>
      </div>
    </section>
  );
};

const ROI_INPUTS = [["revenue", "Monthly Revenue (S$)", 180000, 1000], ["orders", "Monthly Orders", 7000, 100], ["aov", "Average Order Value (S$)", 25.7, 0.5], ["marketing", "Marketing Spend (S$)", 4000, 100], ["delivery", "Delivery Sales (S$)", 60000, 1000], ["repeat", "Repeat Customer %", 38, 1]];

export const RoiCalculator = () => {
  const [v, setV] = useState(Object.fromEntries(ROI_INPUTS.map((x) => [x[0], x[2]])));
  const [show, setShow] = useState(false);
  const out = useMemo(() => {
    const retention = v.revenue * Math.max(0, (50 - v.repeat) / 100) * 0.25;
    const marketing = v.marketing * 1.5;
    const direct = v.delivery * 0.08 * 0.3;
    return { retention, marketing, direct, total: retention + marketing + direct };
  }, [v]);
  return (
    <section className="section" id="roi" data-testid="roi-section">
      <div className="container-x grid lg:grid-cols-[1fr_1fr] gap-12 lg:gap-20">
        <div>
          <SectionHead eyebrow="ROI calculator" title="What could clearer data be worth?" lead="Adjust the numbers to your business. Results are illustrative, not a forecast." />
          <Reveal delay={0.1} className="mt-10 grid sm:grid-cols-2 gap-4">
            {ROI_INPUTS.map(([k, label, , step]) => (
              <label key={k} className="block"><span className="text-xs muted">{label}</span>
                <input type="number" step={step} min={0} className="input mt-1.5 num" value={v[k]} onChange={(e) => setV({ ...v, [k]: Number(e.target.value) })} data-testid={`roi-input-${k}`} />
              </label>
            ))}
          </Reveal>
        </div>
        <Reveal delay={0.15} className="card-2 p-8 sm:p-10 self-start lg:sticky lg:top-28">
          <p className="eyebrow">Current Revenue</p>
          <p className="mt-2 text-3xl font-extrabold num">{fmt.money(v.revenue)} <span className="text-base font-medium muted">/ month</span></p>
          <div className="mt-8 space-y-4">
            {[["Customer Retention Opportunity", out.retention, "Lift repeat rate toward 50% with CRM and loyalty"], ["Marketing Opportunity", out.marketing, "Attributed campaigns at a modelled 1.5× incremental return"], ["Direct Order Opportunity", out.direct, "Shift 8% of delivery sales to direct, saving commission"]].map(([k, n, note]) => (
              <div key={k} className="flex items-start justify-between gap-4 border-t border-white/[0.06] pt-4"><div><p className="text-sm font-medium">{k}</p><p className="text-xs muted mt-1">{note}</p></div><p className="num font-bold text-[var(--gold-2)] shrink-0" data-testid={`roi-out-${k.split(" ")[0].toLowerCase()}`}>{fmt.money(n)}</p></div>
            ))}
          </div>
          <div className="mt-8 pt-6 border-t border-[var(--line-gold)]"><p className="eyebrow">Estimated Revenue Opportunity</p><p className="mt-2 text-4xl font-extrabold num" data-testid="roi-total">{fmt.money(out.total)} <span className="text-base font-medium muted">/ month</span></p><p className="mt-3 text-xs muted">Illustrative opportunity based on assumptions.</p></div>
          <button onClick={() => setShow((s) => !s)} className="mt-6 text-sm text-[var(--text-2)] hover:text-white flex items-center gap-1" data-testid="roi-assumptions-toggle">See assumptions <ChevronDown size={14} className={`transition-transform ${show ? "rotate-180" : ""}`} /></button>
          <AnimatePresence>{show && <motion.ul initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden text-xs muted space-y-2 leading-relaxed" data-testid="roi-assumptions">
            <li className="pt-4">• Retention: 25% of the gap between your repeat rate and 50% is recoverable.</li><li>• Marketing: attributed campaigns return 1.5× incremental revenue on spend.</li><li>• Direct orders: 8% of delivery sales move to direct channels, saving ~30% commission.</li><li>• These multipliers are modelling assumptions, not measured results.</li>
          </motion.ul>}</AnimatePresence>
        </Reveal>
      </div>
    </section>
  );
};

const PLANS = [["Starter", "Single outlet. POS, orders, CRM and the essentials to start the loop."], ["Growth", "Marketing, ads, social, reviews and Cinex AI for brands ready to grow."], ["Multi-Outlet", "Executive analytics, permissions and shared customers across locations."]];

export const Pricing = () => {
  const { open } = useLead();
  return (
    <section className="section bg-[var(--bg-1)] border-y border-white/[0.06]" id="pricing" data-testid="pricing-section">
      <div className="container-x">
        <SectionHead eyebrow="Pricing" title="Simple plans. Coming soon." align="center" lead="We're finalising pricing with early-access partners. Join the list and you'll see it first." />
        <div className="mt-14 grid md:grid-cols-3 gap-5">
          {PLANS.map(([n, b], i) => (
            <Reveal key={n} delay={i * 0.08} className={`card p-8 flex flex-col ${i === 1 ? "border-[var(--line-gold)]" : ""}`}>
              <div className="flex items-center justify-between"><p className="text-xs font-semibold uppercase tracking-[0.2em]">{n}</p>{i === 1 && <span className="tag-gold">Popular</span>}</div>
              <p className="mt-8 text-2xl font-extrabold">Pricing coming soon</p>
              <p className="mt-4 text-sm text-[var(--text-3)] leading-relaxed flex-1">{b}</p>
              <button className={`${i === 1 ? "btn-gold" : "btn-ghost"} btn-md mt-8`} onClick={() => open("early_access")} data-testid={`pricing-cta-${n.toLowerCase().replace(/\s|-/g, "")}`}>Join Early Access</button>
            </Reveal>
          ))}
        </div>
        <Reveal delay={0.2} className="mt-8 text-center"><button className="text-sm text-[var(--text-2)] hover:text-white underline-offset-4 hover:underline" onClick={() => open("sales")} data-testid="pricing-talk-sales">Talk to Sales</button></Reveal>
      </div>
    </section>
  );
};
