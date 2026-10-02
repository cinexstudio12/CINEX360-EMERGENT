import { motion, useReducedMotion } from "framer-motion";

export const Reveal = ({ children, delay = 0, className = "", y = 24, ...rest }) => {
  const reduce = useReducedMotion();
  return (
    <motion.div
      className={className}
      initial={reduce ? false : { opacity: 0, y }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-80px" }}
      transition={{ duration: 0.7, delay, ease: [0.22, 1, 0.36, 1] }}
      {...rest}
    >
      {children}
    </motion.div>
  );
};

export const MaskedLines = ({ lines, className = "", delay = 0 }) => {
  const reduce = useReducedMotion();
  return (
    <span>
      {lines.map((l, i) => (
        <span key={i} className="block overflow-hidden pb-[0.16em] -mb-[0.08em]">
          <motion.span
            className={`block ${className}`}
            initial={reduce ? false : { y: "110%" }}
            animate={{ y: 0 }}
            transition={{ duration: 0.9, delay: delay + i * 0.12, ease: [0.22, 1, 0.36, 1] }}
          >
            {l}
          </motion.span>
        </span>
      ))}
    </span>
  );
};

export const Logo = ({ className = "", size = 26, wordmark = true }) => (
  <span className={`inline-flex items-center gap-3 ${className}`}>
    <img src="/logo-cnx.png" alt="CNX" height={size} className="shrink-0 w-auto" style={{ height: size }} />
    {wordmark && <span className="text-[17px] font-extrabold tracking-[-0.02em] border-l border-white/15 pl-3 leading-none">Cinex<span className="text-[var(--gold)]">360</span></span>}
  </span>
);

export const LogoLockup = ({ className = "" }) => (
  <img src="/logo-cnx-black.png" alt="CNX · Cinex360" className={`h-auto ${className}`} loading="lazy" />
);

export const SectionHead = ({ eyebrow, title, lead, align = "left", className = "" }) => (
  <div className={`${align === "center" ? "text-center mx-auto" : ""} max-w-3xl ${className}`}>
    {eyebrow && <Reveal><p className="eyebrow mb-5">{eyebrow}</p></Reveal>}
    <Reveal delay={0.05}><h2 className="h2">{title}</h2></Reveal>
    {lead && <Reveal delay={0.1}><p className="lead mt-6">{lead}</p></Reveal>}
  </div>
);
