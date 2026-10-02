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

export const Logo = ({ className = "", size = 26 }) => (
  <span className={`inline-flex items-center gap-2.5 ${className}`}>
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true">
      <circle cx="32" cy="32" r="17" fill="none" stroke="#D4AF37" strokeWidth="5" />
      <circle cx="32" cy="32" r="5" fill="#E5C76B" />
      <path d="M32 15 L32 6" stroke="#F2DA8A" strokeWidth="4" strokeLinecap="round" />
    </svg>
    <span className="text-[17px] font-extrabold tracking-[-0.02em]">
      Cinex<span className="text-[var(--gold)]">360</span>
    </span>
  </span>
);

export const SectionHead = ({ eyebrow, title, lead, align = "left", className = "" }) => (
  <div className={`${align === "center" ? "text-center mx-auto" : ""} max-w-3xl ${className}`}>
    {eyebrow && <Reveal><p className="eyebrow mb-5">{eyebrow}</p></Reveal>}
    <Reveal delay={0.05}><h2 className="h2">{title}</h2></Reveal>
    {lead && <Reveal delay={0.1}><p className="lead mt-6">{lead}</p></Reveal>}
  </div>
);
