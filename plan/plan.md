# Cinex360 — Premium F&B Growth & Operations Platform Website

A premium marketing website for Cinex360, the growth operating system for F&B businesses, with a fully clickable simulated product inside it.
Everything shown is realistic demo data for a fictional Singapore brand (Sora Kitchen); no real integrations, no fake customers or claims.

## Who it's for

- Owners of restaurants, cafés, bars, bakeries, QSRs, cloud kitchens and dessert/beverage shops who are not technical and want to understand the product in ~30 seconds.
- Marketing and operations managers at restaurant groups, multi-outlet brands and franchises evaluating an all-in-one platform.
- Early-access prospects and sales leads in Singapore first, international later.

## Core features and experience

**Marketing site (homepage and section pages)**
- Sticky transparent nav that turns to blurred black glass on scroll; Product mega-menu grouped into six categories (Sell, Orders, Customers, Marketing, Operations, Grow); Solutions, Integrations, Why Cinex360, Pricing, Resources; Login, Book Demo, Get Started.
- Fullscreen black hero with masked line-by-line headline reveal ("Run your entire F&B business. And grow it.") and an animated product interface showing orders flowing in from Walk-in, GrabFood, foodpanda, Swiggy, Zomato, Website and QR into one dashboard, then cascading Order → Customer → Revenue → Inventory → Marketing intelligence. Subtle parallax tilt on the hero mockup.
- Connectivity strip: slow monochrome marquee of 18 integration-style logos, discreetly labelled "Integration-ready ecosystem · simulated in demo".
- Core story: "One restaurant. Too many systems." — 12 floating system cards animate into a single Cinex360 block, then "One business. One view."
- SELL → KNOW → ENGAGE → GROW loop section; "How Cinex360 works" in three steps (Connect, Understand, Grow).
- Interactive 60-second Product Tour with five tabs (Orders, Customers, Marketing, Operations, Growth) switching the mockup.
- Daily Action Center ("What should I do today?") with 3–5 actions, and Revenue Opportunity Center cards labelled as simulated estimates.
- Solutions by business type: eight selectable cards that dynamically change the recommended capabilities.
- ROI calculator with six inputs, illustrative outputs, "See assumptions" expander, and clear non-guarantee wording.
- Pricing with Starter / Growth / Multi-Outlet placeholders, "Pricing coming soon", Join Early Access and Talk to Sales.
- "Built for the realities of modern F&B" use-case scenarios (owner, marketing manager, operations manager) — explicitly not testimonials.
- Final CTA and full footer (Product, Solutions, Integrations, Resources, Company, Legal, social links).
- SEO-friendly pages for /pos, /orders, /delivery, /crm, /marketing, /social-media, /ads, /loyalty, /reviews, /menu-intelligence, /inventory, /analytics, /competitors, /ai, /integrations, /restaurants, /cafes, /cloud-kitchens, /multi-outlet — each follows PROBLEM → CINEX360 → RESULT, with a relevant demo module embedded and unique metadata.

**Interactive product demo (full-screen /demo, also embedded on homepage)**
- Collapsible sidebar with 15 modules; greeting "Good morning, Sarah"; outlet selector (All / Orchard / Marina Bay / Bugis) and date filter that actually change the numbers.
- Full-depth modules: Home dashboard (8 KPIs, 4 charts, Cinex360 Insights), Unified Orders (status tabs, Accept → Preparing → Ready → Complete transitions), POS (categories, cart, modifiers, discount, notes, split bill, dine-in/takeaway, table selection, Cash/Card/PayNow/Wallet, "Processing…" → "Payment Successful ✓" → receipt), Customers CRM (table, segments, full profile with timeline), Marketing (KPIs, campaign builder with audience/offer/channel, AI-generated message), Ads (Meta/Google/TikTok metrics, campaign wizard with objective, audience, budget slider, creative preview, simulated launch, "Demo Mode — advertising APIs not connected"), Social (calendar, scheduled posts, caption/image-idea generation, analytics), Reviews (aggregate ratings, filters, Generate AI Reply), Analytics (seven tabs, date filters, each chart answers a business question), AI Assistant (floating "Ask Cinex AI", suggested questions, contextual answers with recommended actions and buttons that navigate), Integrations (eight categories, Connect → demo modal).
- Lighter demo screens: Tables floor plan, Kitchen Display, Delivery Hub comparison, Loyalty builder, Menu Intelligence matrix, Inventory, Reservations, Staff & permissions, Multi-outlet executive view, Competitor Intelligence map, Settings.
- Mobile: dedicated layouts, bottom navigation (Home, Orders, Marketing, Analytics, More), tables become cards, charts simplify.

**Lead capture**
- Book Demo, Join Early Access, Get Started and Talk to Sales open a short form; submissions are stored in the backend and a confirmation is shown.

## User flow

1. Visitor lands on the hero, watches the headline reveal and orders flow into the dashboard; understands "one platform to run and grow F&B" in seconds.
2. Scrolls through the connectivity strip, the "too many systems" story, the SELL → KNOW → ENGAGE → GROW loop and the embedded product tour.
3. Clicks "See Cinex360 in Action" to open the full-screen demo; switches outlets, accepts orders, rings up a POS sale, opens a customer profile, builds a campaign, asks Cinex AI a question.
4. Returns to the site, picks their business type, tries the ROI calculator, reads pricing.
5. Clicks Join Early Access or Book Demo, submits the form, sees confirmation.

## UI/UX feel

- Near-black (#050505) with charcoal layers, white primary text, gold (#D4AF37 / #E5C76B / #F2DA8A) used sparingly for key buttons, selected states, numbers, thin borders and small icons.
- Apple-level restraint: large bold sans-serif typography (64–80px hero), generous whitespace, progressive disclosure, never more than a handful of ideas on screen.
- Motion is premium and purposeful: masked text reveals, staggered scroll-reveals, smooth momentum scrolling, micro-interactions on every control, one parallax hero moment; honours reduced-motion preference.
- Original typographic Cinex360 wordmark with a simple gold SVG mark used as favicon.
- Discreet "Demo Data", "Simulation", "Integration Ready", "Estimated Opportunity" labels that never overwhelm the product.

## Implementation phases

**Phase 1 — Built now (MVP)**
- Complete premium homepage with all sections listed above, nav with mega-menu, footer.
- Full-screen /demo with full-depth core modules (Home, Orders, POS, CRM, Marketing, Ads, Social, Reviews, Analytics, AI Assistant, Integrations) and lighter versions of the remaining modules.
- Product Tour, Solutions selector, ROI calculator, Daily Action Center, Revenue Opportunity Center, pricing placeholders.
- Lead capture forms stored in the backend.
- All 19 SEO pages with unique metadata.
- Responsive layouts with mobile bottom navigation for the demo.
- Mock service adapters for every data domain so real APIs can replace them later.

**Phase 2 — Deepen the product demo**
- Bring the lighter modules (Tables, KDS, Delivery Hub, Loyalty, Menu Intelligence, Inventory, Reservations, Staff, Multi-outlet, Competitors) to full interactive depth.
- Resources section with articles/guides; Login screen (demo sign-in only).
- Guided onboarding tooltips inside the demo; shareable deep links to a specific demo module.

**Phase 3 — Go-to-market readiness**
- Real LLM-powered Cinex AI and content generation; simple admin view of captured leads; email confirmations.
- Real pricing, localisation (currencies/markets beyond Singapore), analytics tracking and A/B testing of CTAs.
- First real integration adapters replacing mocks (e.g. a delivery platform or payments provider).

## Assumptions

- Interactive dashboard lives at a dedicated full-screen /demo route and is also embedded as a framed preview on the homepage (option a).
- Lead forms (Book Demo, Early Access, Get Started, Talk to Sales) store submissions in the backend without an admin UI yet.
- All AI features (Cinex AI, campaign copy, captions, review replies) are scripted simulations driven by the demo data — no real LLM in Phase 1, matching the "no external APIs" brief.
- Logo is an original typographic wordmark plus a simple gold geometric SVG mark; no uploaded asset.
- Login opens a modal explaining the product is in early access and offering the demo; no real authentication.
- Resources in the nav links to a compact placeholder section (Guides, Blog, Help — "coming soon") rather than full articles.
- Demo business is Sora Kitchen with outlets Orchard, Marina Bay, Bugis (Tampines appears only in the multi-outlet comparison, as in the brief); currency SGD; all numbers internally consistent (revenue ≈ orders × AOV, ROAS = marketing revenue ÷ ad spend).
- Integration logos are rendered as monochrome text/mark cards rather than official brand assets, to avoid implying partnerships.
- Product imagery (menu items in POS, tour mockups) uses curated stock food photography treated in the dark/gold style.
- Typeface: a clean modern sans-serif in the Inter/Manrope family as requested.
