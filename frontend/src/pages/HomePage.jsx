import { lazy, Suspense } from "react";
import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { useSeo } from "@/hooks/useSeo";
import { Nav } from "@/components/site/Nav";
import { Footer } from "@/components/site/Footer";
import { Hero } from "@/components/site/Hero";
import { Reveal, SectionHead } from "@/components/site/primitives";
import { ConnectivityStrip, StorySection, LoopSection, HowItWorks, UseCases, Resources, FinalCta } from "@/components/site/Sections";
import { ProductTour, ActionCenter, OpportunityCenter, Solutions, RoiCalculator, Pricing } from "@/components/site/Interactive";

const DemoShell = lazy(() => import("@/demo/DemoShell").then((m) => ({ default: m.DemoShell })));

export default function HomePage() {
  useSeo("Cinex360 | F&B Growth & Operations Platform", "Connect orders, customers, marketing and operations in one platform built to help modern F&B businesses understand and grow their revenue.");
  return (
    <>
      <Nav />
      <main>
        <Hero />
        <ConnectivityStrip />
        <StorySection />
        <LoopSection />
        <ProductTour />
        <section className="section" id="demo-preview" data-testid="embedded-demo-section">
          <div className="container-x">
            <div className="flex flex-col md:flex-row md:items-end justify-between gap-6">
              <SectionHead eyebrow="Interactive demo" title="Click around. It all works." lead="A real, clickable Cinex360 workspace running on demo data for Sora Kitchen, a fictional Singapore brand." />
              <Reveal><Link to="/demo" className="btn-gold btn-md" data-testid="open-fullscreen-demo-btn">Open full-screen demo <ArrowRight size={16} /></Link></Reveal>
            </div>
            <Reveal delay={0.1} className="mt-12 relative">
              <Suspense fallback={<div className="h-[720px] card grid place-items-center text-sm muted">Loading demo…</div>}><DemoShell embedded /></Suspense>
            </Reveal>
          </div>
        </section>
        <ActionCenter />
        <OpportunityCenter />
        <HowItWorks />
        <Solutions />
        <RoiCalculator />
        <Pricing />
        <UseCases />
        <Resources />
        <FinalCta />
      </main>
      <Footer />
    </>
  );
}
