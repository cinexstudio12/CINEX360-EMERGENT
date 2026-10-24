import { lazy, Suspense } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { useSeo } from "@/hooks/useSeo";
import { Nav } from "@/components/site/Nav";
import { Footer } from "@/components/site/Footer";
import { Reveal } from "@/components/site/primitives";
import { FinalCta } from "@/components/site/Sections";
import { useLead } from "@/components/site/LeadModal";
import { FEATURE_PAGES, SOLUTIONS } from "@/data/site";

const DemoShell = lazy(() => import("@/demo/DemoShell").then((m) => ({ default: m.DemoShell })));

export default function FeaturePage() {
  const { pathname } = useLocation();
  const p = FEATURE_PAGES[pathname];
  useSeo(`${p.seo} | Cinex360`, `${p.solution} ${p.result}`);
  const sol = p.solution_id ? SOLUTIONS.find((s) => s.id === p.solution_id) : null;

  return (
    <>
      <Nav />
      <main className="pt-32">
        <section className="container-x pb-20" data-testid="feature-hero">
          <Reveal><p className="eyebrow mb-6">{p.title}</p></Reveal>
          <div className="grid lg:grid-cols-3 gap-10 lg:gap-16">
            <Reveal className="lg:col-span-2"><h1 className="h1 max-w-3xl">{p.solution.split(" — ")[0].split(". ")[0]}.</h1></Reveal>
          </div>
          <div className="mt-16 grid md:grid-cols-3 gap-px bg-white/[0.06] rounded-2xl overflow-hidden border border-white/[0.06]">
            {[["Problem", p.problem], ["Cinex360", p.solution], ["Business result", p.result]].map(([k, v], i) => (
              <Reveal key={k} delay={i * 0.08} className="bg-[var(--bg)] p-8"><p className={`eyebrow ${i === 1 ? "" : "text-[var(--text-3)]"}`}>{k}</p><p className={`mt-5 leading-relaxed ${i === 1 ? "text-lg text-white" : "text-base text-[var(--text-2)]"}`}>{v}</p></Reveal>
            ))}
          </div>
          {sol && <Reveal delay={0.2} className="mt-10 flex flex-wrap gap-2">{sol.caps.map((c) => <span key={c} className="px-4 py-2 rounded-full border border-[var(--line-gold)] text-sm">{c}</span>)}</Reveal>}
          <Reveal delay={0.25} className="mt-10 flex flex-wrap gap-3">
            <Link to={`/demo?m=${p.module}${p.tab ? `&t=${p.tab}` : ""}`} className="btn-gold btn-lg" data-testid="feature-view-demo-btn">View Demo <ArrowRight size={18} /></Link>
          </Reveal>
        </section>
        <section className="container-x pb-24" data-testid="feature-demo">
          <Reveal><div className="flex items-center justify-between mb-6"><p className="text-sm text-[var(--text-2)]">Try it — this is the live demo module.</p><span className="tag-demo">Demo data</span></div></Reveal>
          <Reveal delay={0.1}><Suspense fallback={<div className="h-[720px] card grid place-items-center text-sm muted">Loading demo…</div>}><DemoShell key={pathname} embedded initialModule={p.module} initialTab={p.tab || null} /></Suspense></Reveal>
        </section>
        <FinalCta />
      </main>
      <Footer />
    </>
  );
}

export function WorkspacePage() {
  const [sp] = useSearchParams();
  useSeo("Workspace | Cinex360", "Your Cinex360 workspace.");
  return <Suspense fallback={<div className="min-h-screen bg-[var(--bg)]" />}><DemoShell workspace initialModule={sp.get("m") || "home"} initialTab={sp.get("t") || null} /></Suspense>;
}

export function DemoPage() {
  const [sp] = useSearchParams();
  useSeo("Interactive Demo | Cinex360", "Click through the Cinex360 workspace: orders, customers, marketing, ads, analytics and Cinex AI on demo data.");
  return <Suspense fallback={<div className="min-h-screen grid place-items-center text-sm muted">Loading demo…</div>}><DemoShell initialModule={sp.get("m") || "home"} initialTab={sp.get("t") || null} /></Suspense>;
}

const LEGAL = {
  privacy: ["Privacy", "Cinex360 is currently a prototype. Lead forms store your name, email and business details so we can contact you about early access. No payment, customer or transaction data is collected by this demo. Demo dashboards run entirely in your browser on fictional data."],
  terms: ["Terms", "The Cinex360 website and interactive demo are provided for evaluation purposes. All figures are simulated and do not represent guaranteed revenue, ROI or performance. Brand names shown belong to their owners; no partnership or live integration is implied."],
  security: ["Security", "Production Cinex360 is being designed with encrypted data in transit and at rest, role-based permissions and audit logs. This prototype does not process live payments or hold payment licences. Full security documentation will be published before launch."],
};
export function LegalPage() {
  const { pathname } = useLocation();
  const key = pathname.split("/").pop();
  const [title, body] = LEGAL[key] || LEGAL.terms;
  useSeo(`${title} | Cinex360`);
  const { open } = useLead();
  return (
    <>
      <Nav />
      <main className="pt-36 pb-32 container-x max-w-3xl" data-testid="legal-page">
        <p className="eyebrow mb-6">Legal</p><h1 className="h2">{title}</h1><p className="lead mt-8">{body}</p>
        <button className="btn-ghost btn-md mt-10" onClick={() => open("contact")} data-testid="legal-contact-btn">Contact us</button>
      </main>
      <Footer />
    </>
  );
}

export function NotFound() {
  useSeo("Page not found | Cinex360");
  return (
    <>
      <Nav />
      <main className="min-h-screen grid place-items-center container-x text-center" data-testid="not-found">
        <div><p className="eyebrow mb-6">404</p><h1 className="h2">This page isn't on the menu.</h1><Link to="/" className="btn-gold btn-md mt-10">Back to home</Link></div>
      </main>
    </>
  );
}
