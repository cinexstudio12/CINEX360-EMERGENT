import { useRef } from "react";
import { motion, useReducedMotion, useScroll, useTransform } from "framer-motion";
import { Reveal, SectionHead, Logo } from "./primitives";
import { useLead } from "./LeadModal";
import { INTEGRATION_LOGOS } from "@/data/site";

export const ConnectivityStrip = () => (
  <section className="py-20 border-y border-white/[0.06] overflow-hidden" data-testid="connectivity-strip">
    <div className="container-x flex flex-col md:flex-row md:items-end justify-between gap-6 mb-12">
      <Reveal><h2 className="h3 max-w-md">Your restaurant already uses multiple platforms. <span className="text-[var(--text-2)]">Cinex360 brings the data together.</span></h2></Reveal>
      <Reveal delay={0.1}><span className="tag-demo">Integration-ready ecosystem · simulated in demo</span></Reveal>
    </div>
    <div className="relative [mask-image:linear-gradient(90deg,transparent,black_10%,black_90%,transparent)]">
      <div className="flex w-max marquee gap-3">
        {[...INTEGRATION_LOGOS, ...INTEGRATION_LOGOS].map((l, i) => (
          <div key={i} className="h-14 min-w-[150px] px-6 grid place-items-center rounded-xl border border-white/[0.06] bg-white/[0.02] text-sm font-semibold text-[var(--text-2)] tracking-tight select-none">{l}</div>
        ))}
      </div>
    </div>
  </section>
);

const SYSTEMS = ["POS", "GrabFood", "foodpanda", "CRM", "Instagram", "Meta Ads", "Google Ads", "WhatsApp", "Reservations", "Inventory", "Reviews", "Analytics"];
const SCATTER = [[-42, -36], [38, -40], [-58, -8], [52, -6], [-30, 28], [34, 30], [-10, -48], [8, 44], [-54, 16], [56, 18], [-16, 12], [20, -22]];

export const StorySection = () => {
  const ref = useRef(null);
  const reduce = useReducedMotion();
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start 80%", "end 60%"] });
  const p = useTransform(scrollYProgress, [0.15, 0.7], [0, 1]);
  const titleOp = useTransform(scrollYProgress, [0.1, 0.5, 0.6], [1, 1, 0]);
  const afterOp = useTransform(scrollYProgress, [0.6, 0.85], [0, 1]);
  const logoScale = useTransform(p, [0, 1], [0.6, 1]);

  return (
    <section ref={ref} className="section relative overflow-hidden" id="story" data-testid="story-section">
      <div className="container-x">
        <div className="relative h-[420px] sm:h-[520px] grid place-items-center">
          <motion.div style={{ opacity: reduce ? 1 : titleOp }} className="absolute top-0 left-0 right-0 text-center z-10">
            <h2 className="h2">One restaurant.<br /><span className="text-[var(--text-3)]">Too many systems.</span></h2>
          </motion.div>
          {SYSTEMS.map((s, i) => {
            const [sx, sy] = SCATTER[i];
            return <FloatingCard key={s} label={s} p={p} sx={sx} sy={sy} reduce={reduce} />;
          })}
          <motion.div style={{ scale: reduce ? 1 : logoScale, opacity: reduce ? 1 : p }} className="relative z-20 card-2 px-10 py-6 border-[var(--line-gold)] shadow-[0_0_80px_rgba(212,175,55,0.12)]">
            <Logo size={32} />
          </motion.div>
        </div>
        <motion.div style={{ opacity: reduce ? 1 : afterOp }} className="text-center mt-10">
          <h2 className="h2">One business.<br /><span className="gold-text">One view.</span></h2>
          <p className="lead mt-6 max-w-xl mx-auto">Cinex360 brings sales, customers, marketing and operations into one clear workspace.</p>
        </motion.div>
      </div>
    </section>
  );
};

const FloatingCard = ({ label, p, sx, sy, reduce }) => {
  const x = useTransform(p, [0, 1], [`${sx}vw`, "0vw"]);
  const y = useTransform(p, [0, 1], [`${sy * 0.7}vh`, "0vh"]);
  const opacity = useTransform(p, [0, 0.8, 1], [1, 0.6, 0]);
  const scale = useTransform(p, [0, 1], [1, 0.5]);
  return (
    <motion.div style={reduce ? { opacity: 0 } : { x, y, opacity, scale }} className="absolute px-4 py-2.5 rounded-xl border border-white/10 bg-[var(--bg-2)] text-sm font-medium text-[var(--text-2)] shadow-lg">{label}</motion.div>
  );
};

const LOOP = [
  ["Sell", "Capture orders from every channel.", "POS, QR, website, delivery platforms and walk-ins — every sale becomes data."],
  ["Know", "Understand customers, menu, marketing and performance.", "Who returns, what sells, which channel is profitable, what the market is doing."],
  ["Engage", "Reach customers through ads, social, WhatsApp and email.", "Target the right segment with the right offer, then measure revenue — not clicks."],
  ["Grow", "Use AI-powered recommendations to act on revenue opportunities.", "Cinex360 tells you what to do today, and lets you launch it in one click."],
];

export const LoopSection = () => (
  <section className="section bg-[var(--bg-1)] border-y border-white/[0.06]" id="why" data-testid="loop-section">
    <div className="container-x">
      <SectionHead eyebrow="Why Cinex360" title={<>Not another dashboard. <span className="text-[var(--text-3)]">A loop that compounds.</span></>} lead="Every order should create useful data, and that data should help your restaurant generate its next order." />
      <div className="mt-16 grid md:grid-cols-2 lg:grid-cols-4 gap-px bg-white/[0.06] rounded-2xl overflow-hidden border border-white/[0.06]">
        {LOOP.map(([k, t, b], i) => (
          <Reveal key={k} delay={i * 0.08} className="bg-[var(--bg)] p-8 lg:p-9 group">
            <div className="flex items-center justify-between mb-10">
              <span className="eyebrow">{String(i + 1).padStart(2, "0")}</span>
              <span className="text-[var(--text-3)] group-hover:text-[var(--gold)] transition-colors">→</span>
            </div>
            <h3 className="text-3xl font-extrabold tracking-tight">{k}</h3>
            <p className="mt-4 text-sm text-white leading-relaxed">{t}</p>
            <p className="mt-3 text-sm text-[var(--text-3)] leading-relaxed">{b}</p>
          </Reveal>
        ))}
      </div>
    </div>
  </section>
);

const STEPS = [
  ["01", "Connect", "Connect your POS, delivery platforms, marketing channels and customer touchpoints."],
  ["02", "Understand", "Cinex360 turns scattered restaurant data into one clear business view."],
  ["03", "Grow", "Get recommended actions, launch campaigns and measure what actually drives revenue."],
];

export const HowItWorks = () => (
  <section className="section" id="how" data-testid="how-section">
    <div className="container-x">
      <SectionHead eyebrow="How Cinex360 works" title="Three steps. No complexity." align="center" />
      <div className="mt-16 grid md:grid-cols-3 gap-6 relative">
        <div className="hidden md:block absolute top-[52px] left-[16%] right-[16%] hairline" />
        {STEPS.map(([n, t, b], i) => (
          <Reveal key={n} delay={i * 0.1} className="text-center px-4">
            <div className="mx-auto h-[104px] w-[104px] rounded-full border border-[var(--line-gold)] bg-[var(--bg)] grid place-items-center relative z-10">
              <span className="text-2xl font-extrabold text-[var(--gold)] num">{n}</span>
            </div>
            <h3 className="mt-7 text-2xl font-bold uppercase tracking-[0.12em]">{t}</h3>
            <p className="mt-4 text-sm text-[var(--text-2)] leading-relaxed max-w-xs mx-auto">{b}</p>
          </Reveal>
        ))}
      </div>
    </div>
  </section>
);

const CASES = [
  ["Restaurant Owner", "See every sales channel without switching dashboards.", "Dine-in, delivery, website and QR in one revenue number — with the margin behind each."],
  ["Marketing Manager", "Know which campaigns actually generated orders.", "Attribute WhatsApp, email and paid campaigns to real revenue instead of opens and clicks."],
  ["Operations Manager", "Track outlets, orders and inventory together.", "Compare outlets, watch prep times and get stock alerts before an item is 86'd."],
];

export const UseCases = () => (
  <section className="section bg-[var(--bg-1)] border-y border-white/[0.06]" data-testid="usecases-section">
    <div className="container-x">
      <SectionHead eyebrow="Built for the realities of modern F&B" title="Designed around the people who run the business." lead="Cinex360 is a prototype — these are the scenarios it's built for, not testimonials." />
      <div className="mt-14 grid md:grid-cols-3 gap-5">
        {CASES.map(([r, h, b], i) => (
          <Reveal key={r} delay={i * 0.08} className="card p-8 hover:border-[var(--line-gold)] transition-colors">
            <p className="eyebrow">{r}</p>
            <p className="mt-6 text-xl font-bold leading-snug">“{h}”</p>
            <p className="mt-4 text-sm text-[var(--text-3)] leading-relaxed">{b}</p>
          </Reveal>
        ))}
      </div>
    </div>
  </section>
);

export const Resources = () => (
  <section className="py-20" id="resources" data-testid="resources-section">
    <div className="container-x grid md:grid-cols-[1fr_2fr] gap-10 items-start">
      <div><p className="eyebrow mb-4">Resources</p><h2 className="h3">Guides for growing F&B brands.</h2></div>
      <div className="grid sm:grid-cols-3 gap-4">
        {[["Guides", "Playbooks on retention, delivery margins and menu pricing."], ["Blog", "Notes on building the F&B growth operating system."], ["Help", "Setup guides and answers for early-access teams."]].map(([t, b]) => (
          <div key={t} className="card p-6"><div className="flex items-center justify-between"><p className="font-bold">{t}</p><span className="tag-demo">Coming soon</span></div><p className="mt-3 text-sm text-[var(--text-3)] leading-relaxed">{b}</p></div>
        ))}
      </div>
    </div>
  </section>
);

export const FinalCta = () => {
  const { open } = useLead();
  return (
    <section className="section relative overflow-hidden grain" data-testid="final-cta-section">
      <div className="absolute inset-0 pointer-events-none" aria-hidden><div className="absolute left-1/2 bottom-[-30%] h-[60vh] w-[80vw] -translate-x-1/2 rounded-full bg-[radial-gradient(ellipse_at_center,rgba(212,175,55,0.12),transparent_60%)]" /></div>
      <div className="container-x relative text-center">
        <Reveal><h2 className="h2 max-w-4xl mx-auto">Your restaurant already creates the data. <span className="gold-text">Cinex360 helps you use it.</span></h2></Reveal>
        <Reveal delay={0.1}><p className="lead mt-8 max-w-2xl mx-auto">Connect your sales, customers, marketing and operations—and turn them into clearer decisions and more growth opportunities.</p></Reveal>
        <Reveal delay={0.15} className="mt-10 flex flex-col sm:flex-row gap-3 justify-center">
          <button className="btn-gold btn-lg" onClick={() => open("early_access")} data-testid="final-early-access-btn">Join Early Access</button>
          <button className="btn-ghost btn-lg" onClick={() => open("demo")} data-testid="final-book-demo-btn">Book Demo</button>
        </Reveal>
      </div>
    </section>
  );
};
