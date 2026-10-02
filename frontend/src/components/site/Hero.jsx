import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { AnimatePresence, motion, useMotionValue, useReducedMotion, useSpring, useTransform } from "framer-motion";
import { ArrowRight, Check } from "lucide-react";
import { MaskedLines } from "./primitives";
import { useLead } from "./LeadModal";

const SOURCES = ["Walk-in", "GrabFood", "foodpanda", "Swiggy", "Zomato", "Website", "QR Order"];
const CASCADE = ["Order received", "Customer profile updated", "Revenue updated", "Inventory updated", "Marketing intelligence updated"];
const FEED = [
  ["GrabFood", "#GF-2381", "2× Truffle Burger, 1× Fries", "S$34.80"],
  ["Walk-in", "#DI-1044", "1× Ribeye, 1× Caesar", "S$67.60"],
  ["Website", "#WB-0912", "2× Truffle Pasta", "S$55.70"],
  ["QR Order", "#QR-3310", "1× Wings, 2× Drinks", "S$25.30"],
  ["foodpanda", "#FP-7729", "1× Chicken Burger", "S$21.80"],
  ["Zomato", "#ZM-2207", "2× Chicken Burger", "S$31.80"],
  ["Swiggy", "#SW-5581", "2× Fries, 2× Iced Tea", "S$31.60"],
];

export const Hero = () => {
  const { open } = useLead();
  return (
    <section className="relative min-h-screen flex flex-col justify-center pt-28 pb-16 overflow-hidden grain" data-testid="hero-section">
      <div className="absolute inset-0 pointer-events-none" aria-hidden>
        <div className="absolute left-1/2 top-[-20%] h-[70vh] w-[90vw] -translate-x-1/2 rounded-full bg-[radial-gradient(ellipse_at_center,rgba(212,175,55,0.10),transparent_60%)]" />
      </div>
      <div className="container-x relative grid lg:grid-cols-[1.05fr_1fr] gap-14 lg:gap-10 items-center">
        <div>
          <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.1 }} className="eyebrow mb-7">The growth operating system for F&B</motion.p>
          <h1 className="h1" data-testid="hero-headline">
            <MaskedLines lines={["Run your entire", "F&B business."]} />
            <MaskedLines lines={["And grow it."]} delay={0.3} className="gold-text" />
          </h1>
          <motion.p initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.6, duration: 0.7 }} className="lead mt-8 max-w-lg">
            Orders, customers, marketing and operations connected in one intelligent platform.
          </motion.p>
          <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.75, duration: 0.7 }} className="mt-10 flex flex-col sm:flex-row gap-3">
            <button className="btn-gold btn-lg" onClick={() => open("early_access")} data-testid="hero-start-free-btn">Start Free</button>
            <Link to="/demo" className="btn-ghost btn-lg" data-testid="hero-see-demo-btn">See Cinex360 in Action <ArrowRight size={18} /></Link>
          </motion.div>
          <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 1 }} className="mt-8 text-xs muted max-w-md leading-relaxed">
            Built for restaurants, cafés, bars, bakeries, cloud kitchens and growing F&B brands.
          </motion.p>
        </div>
        <HeroInterface />
      </div>
    </section>
  );
};

const HeroInterface = () => {
  const reduce = useReducedMotion();
  const ref = useRef(null);
  const mx = useMotionValue(0), my = useMotionValue(0);
  const rx = useSpring(useTransform(my, [-0.5, 0.5], [6, -6]), { stiffness: 120, damping: 20 });
  const ry = useSpring(useTransform(mx, [-0.5, 0.5], [-8, 8]), { stiffness: 120, damping: 20 });
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const id = setInterval(() => setTick((t) => t + 1), 2600);
    return () => clearInterval(id);
  }, []);

  const onMove = (e) => {
    if (reduce) return;
    const r = ref.current.getBoundingClientRect();
    mx.set((e.clientX - r.left) / r.width - 0.5);
    my.set((e.clientY - r.top) / r.height - 0.5);
  };
  const feedIdx = tick % FEED.length;
  const stage = tick % (CASCADE.length + 1);
  const visible = [FEED[feedIdx], FEED[(feedIdx + FEED.length - 1) % FEED.length], FEED[(feedIdx + FEED.length - 2) % FEED.length]];

  return (
    <motion.div ref={ref} onMouseMove={onMove} onMouseLeave={() => { mx.set(0); my.set(0); }} style={{ rotateX: reduce ? 0 : rx, rotateY: reduce ? 0 : ry, transformPerspective: 1400 }} initial={{ opacity: 0, y: 30 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.5, duration: 1 }} className="relative" data-testid="hero-interface">
      <div className="flex flex-wrap gap-2 mb-4 justify-center lg:justify-start" aria-hidden>
        {SOURCES.map((s, i) => (
          <span key={s} className={`text-[11px] px-2.5 py-1 rounded-full border transition-colors duration-500 ${FEED[feedIdx][0] === s ? "border-[var(--gold)] text-[var(--gold-2)]" : "border-white/10 text-[var(--text-3)]"}`}>{s}</span>
        ))}
      </div>
      <div className="card-2 p-5 sm:p-6 shadow-[0_40px_120px_rgba(0,0,0,0.6)]">
        <div className="flex items-center justify-between mb-5">
          <div>
            <p className="text-[11px] muted">Sora Kitchen · All Outlets</p>
            <p className="text-sm font-semibold">Live orders</p>
          </div>
          <span className="flex items-center gap-2 text-[11px] text-[var(--ok)]"><span className="h-1.5 w-1.5 rounded-full bg-[var(--ok)] pulse-dot" />Receiving</span>
        </div>
        <div className="space-y-2 min-h-[156px]">
          <AnimatePresence initial={false}>
            {visible.map((o, i) => (
              <motion.div key={o[1]} layout initial={{ opacity: 0, x: 40, scale: 0.96 }} animate={{ opacity: 1 - i * 0.3, x: 0, scale: 1 }} exit={{ opacity: 0, height: 0, marginBottom: 0 }} transition={{ duration: 0.6, ease: [0.22, 1, 0.36, 1] }} className="flex items-center justify-between rounded-xl border border-white/[0.06] bg-white/[0.02] px-4 py-3">
                <div className="min-w-0">
                  <p className="text-[11px] text-[var(--gold-2)]">{o[0]} <span className="muted">· {o[1]}</span></p>
                  <p className="text-sm truncate">{o[2]}</p>
                </div>
                <p className="text-sm font-semibold num">{o[3]}</p>
              </motion.div>
            ))}
          </AnimatePresence>
        </div>
        <div className="mt-5 pt-5 border-t border-white/[0.06] grid grid-cols-3 gap-3">
          {[["Revenue", "S$8,420"], ["Orders", "327"], ["ROAS", "6.8x"]].map(([k, v]) => (
            <div key={k}><p className="text-[11px] muted">{k}</p><p className="text-base font-bold num text-white">{v}</p></div>
          ))}
        </div>
      </div>
      <div className="mt-4 card p-4 sm:p-5">
        <ul className="space-y-2">
          {CASCADE.map((c, i) => {
            const done = i < stage;
            return (
              <li key={c} className="flex items-center gap-3 text-xs">
                <span className={`h-4 w-4 rounded-full grid place-items-center border transition-colors duration-500 ${done ? "bg-[var(--gold)] border-[var(--gold)] text-black" : "border-white/15"}`}>{done && <Check size={10} strokeWidth={3} />}</span>
                <span className={`transition-colors duration-500 ${done ? "text-white" : "muted"}`}>{c}</span>
                {i < CASCADE.length - 1 && <span className="muted">→</span>}
              </li>
            );
          })}
        </ul>
      </div>
    </motion.div>
  );
};
