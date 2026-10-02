# Cinex360 — PRD

## Original problem statement
Build a premium, Apple-simple marketing website for Cinex360, an all-in-one F&B growth & operations platform (SELL → KNOW → ENGAGE → GROW), with a realistic, fully clickable simulated product demo (dashboard, orders, POS, CRM, marketing, ads, social, reviews, menu intelligence, inventory, analytics, competitors, integrations, AI assistant). No real external APIs; all data is demo data for fictional "Sora Kitchen" (Singapore, SGD). Clean service-adapter architecture so real APIs can replace mocks later. Legal accuracy: no fake customers/testimonials/partnerships/guarantees.

## Architecture
- Frontend: React 19 + Tailwind + framer-motion + recharts, lazy-loaded routes and demo modules.
  - `src/data/demo.js` — internally consistent seed data (revenue = orders × AOV; ROAS = marketing rev ÷ ad spend).
  - `src/services/index.js` — mock service adapters (analyticsService, posService, ordersService, deliveryService, customerService, marketingService, whatsappService, metaAds/googleAds/tiktokAdsService, socialService, reviewsService, menuService, inventoryService, reservationsService, staffService, competitorService, integrationsService, paymentsService, accountingService, aiService).
  - `src/components/site/*` — Nav (mega-menu), Hero (animated order flow), Sections, Interactive (Tour, Action Center, Opportunities, Solutions, ROI, Pricing), LeadModal (lead capture context), Footer.
  - `src/demo/*` — DemoShell (collapsible sidebar, topbar w/ outlet+date filters, mobile bottom nav, floating Cinex AI), DemoContext (shared state), 15 modules.
  - Pages: `/` home, `/demo` full-screen (supports `?m=module&t=tab`), 19 SEO feature pages (`FEATURE_PAGES` in `src/data/site.js`), `/legal/:doc`, 404.
- Backend: FastAPI + MongoDB. `POST /api/leads`, `GET /api/leads`. Lead types: demo, early_access, get_started, sales, contact.

## User personas
Non-technical F&B owners; marketing & operations managers at groups/franchises; early-access prospects.

## Core requirements (static)
Premium black/gold design; progressive disclosure; every CTA works; demo labels discreet; mobile-specific layouts; SEO pages; simulated AI; lead capture.

## Implemented (2026-06)
- Homepage: hero + animated interface, connectivity marquee, "too many systems" scroll story, SELL/KNOW/ENGAGE/GROW, product tour (5 tabs), embedded demo, Daily Action Center, Revenue Opportunity Center, How it works, Solutions selector (8 types), ROI calculator w/ assumptions, Pricing placeholders, use-case scenarios, Resources (coming soon), Final CTA, footer.
- Nav: sticky glass on scroll, Product mega-menu (6 groups), mobile menu, Login (early-access modal), Book Demo, Get Started.
- Demo: Home KPIs/charts/insights; Orders (status tabs + transitions) / KDS / Delivery Hub; POS (cart, modifiers, discount, split, notes, dine-in/takeaway, table, 4 payment methods, processing → success → receipt; adds order to hub) / Tables floor plan / Reservations; CRM (segments, profile w/ timeline) / Loyalty builder; Marketing (campaign builder, AI message, launch); Social (calendar, create post, caption/image idea); Ads (3-step wizard, budget slider, creative preview, demo-mode label); Reviews (filters, AI reply); Menu Intelligence (matrix, classes, opportunity modal); Inventory (alerts, reorder); Analytics (8 tabs incl. Outlets; date filters); Competitors (map); Integrations (Connect → demo modal); AI Assistant (drawer + page); Settings (staff, permissions, outlets, account).
- Lead capture stored in MongoDB.
- 2026-06 (iteration 2): KDS drag & drop (cards draggable between New/Preparing/Ready columns and onto station chips to reassign Kitchen/Bar/Dessert; tap-to-advance kept for touch) in `demo/modules/Kds.jsx`. Floor plan rewritten in `demo/modules/TablesFloor.jsx` with framer-motion layout animations: Move (guest badge flies to destination), Merge (tables join into a wide "Merged" cell, seats/guests/bills summed), Split. Brand logo added: generated black/gold mark + lockup (`public/logo-mark.jpg`, `public/logo-lockup.jpg`, apple-touch-icon, gradient favicon.svg); used in nav, demo sidebar, footer, og:image.

## Backlog
- P1: deepen lighter modules (KDS stations drag, table merge/move visuals), Resources articles, guided onboarding tooltips, shareable deep links per sub-tab.
- P2: real LLM for Cinex AI/content, admin leads view, email confirmations, real pricing, localisation, first real integration adapter.

## Next tasks
- Act on testing agent report; polish per user feedback.
