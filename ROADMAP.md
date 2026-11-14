# Cinex360 roadmap

Everything runs locally (PostgreSQL in Docker, FastAPI backend, React frontend) until the product works end to end and is covered by tests. Then it moves to Google Cloud in Singapore. Pre-launch requirements are tracked separately in [GO_LIVE.md](GO_LIVE.md).

**Product focus:** a marketing and customer-growth app for **small restaurants**, working alongside their existing POS. It captures customers (QR sign-up, WhatsApp, stamp card, WiFi), brings them back with campaigns, and proves the revenue earned. No ordering, kitchen or payment features. The detailed feature plan is in [TODO.md](TODO.md). Before building beyond Phase 1, **validate with 10–15 small restaurant owners**: how they get customers back today, what they'd pay, and which POS they use.

## Where we are (October 2026)

| Area | Status |
|---|---|
| Marketing website + demo tour (`/demo`) | Done. Sample data only, shown to every visitor |
| PostgreSQL (local, Docker) + Alembic migrations | Done |
| Accounts and team (Phase 1) | Done. Email verification, forgot/reset/change password, login rate limits, staff invitations with owner/manager/staff roles, sign out everywhere, outlets. Mailpit catches email locally |
| Workspace (`/` when signed in) | 12 modules, all on real data: Home, Counter, Customers, Capture, Marketing, Analytics, Ads, POS, Inventory, Integrations, Settings. Staff see Home, Counter, Customers and Settings |
| Customer capture (TODO 2) | Done. QR sign-up per placement with tagged links, WhatsApp opt-in webhook, vouchers with rules, digital stamp card with a daily code, receipt claims, feedback, printable cards, guest WiFi portal (UniFi, Omada, generic) |
| Campaigns and results (TODO 4) | Done. Ready-made campaigns, consent and frequency checks, unique vouchers, control groups with a confidence range, costs and return, before-and-after, ad spend import, monthly report emailed on the 1st |
| Automatic POS imports (TODO 1) | Done. Daily file link, emailed reports, Square connector |
| Menu, recipes, stock (TODO 5) | Done as an optional module: menu CSV/photo, recipes and bulk upload, stock ledger, usage from sales or typical sales, forecast, reorder reminders, supplier order emails |
| Messaging | WhatsApp (Meta Cloud API), SMS (Twilio) and email are wired up, but WhatsApp and SMS only log messages until accounts are connected |
| Background jobs | In-process loop locally; `POST /api/internal/jobs/run` for Cloud Scheduler in production |
| Scope cleanup (October 2026) | Removed everything not on this roadmap: social media, reviews, competitor intelligence, AI assistant, TikTok ads, kitchen display, delivery hub, online/QR ordering, staff shifts, accounting, and empty resources pages. Orders, Menu and Inventory are also removed until item-level POS data exists (Phase 6) |
| Customers (CRM) | Add, search, segments, visits, consent, tags, delete (PDPA erasure) |
| POS data import | **Adaptive importer** for CSV and Excel from any layout: automatic column and date-order detection, line items grouped into bills, preview before saving, remembered layouts, customers recognised by phone, email or POS ID. Also typed-in day totals, import history with undo, and integration requests. Photo reading and the AI mapping fallback are built but need an Anthropic API key |
| Tests | 192 backend tests (unit, integration on a throw-away `cinex360_test` database, plus the older live-server tests); 21 frontend Jest tests; Playwright browser walkthroughs for every flow (kept outside the repo for now). No CI yet |
| Hosting | Production setup ready for the pilot on **Oracle Cloud Always Free** (Singapore): Docker, Caddy with HTTPS, nightly backups, one-command deploy. See [DEPLOY.md](DEPLOY.md). Domain `cinex360.com` (GoDaddy). Google Cloud stays the option for later |
| Version control | One commit (`1ec70d7`) on branch `local-crm-pos`; everything since is uncommitted |

## How we work (applies to every phase)

- **Every feature ships with tests at three levels:**
  - **Unit tests:** pure logic (parsing, validation, segment rules) with no database or network.
  - **Integration tests:** API endpoints against a real, throw-away test database.
  - **End-to-end tests:** the main user journey in a real browser.
- **Definition of done:** tests pass locally and in CI, a migration is included if the data model changed, GO_LIVE.md is updated if something was deferred, and the work is committed.
- **Git:** `main` always works. Each feature goes on its own branch and is merged through a pull request after CI passes.
- **Workspace rule:** sample data appears only in the demo tour. A workspace module goes "live" only when it runs on real data.

---

## Phase 0: Foundation (do first)

**Goal:** the work is safe in Git, and tests run with one command, without a running server and without touching the dev database.

1. **Commit and push** everything done so far (PostgreSQL, auth, CRM, POS import, workspace).
2. **Backend test setup:**
   - Run the FastAPI app in-process (`httpx` + `ASGITransport`) instead of calling `localhost:8001`.
   - Use a separate `cinex360_test` database, built from the Alembic migrations at the start of the test run and cleaned between tests.
   - Split the tests into `tests/unit/` and `tests/integration/`.
   - Add `pytest-asyncio` and `pytest-cov`, and report test coverage.
3. **Backend unit tests** for existing logic:
   - phone normalisation;
   - date, amount and party-size parsing;
   - CSV reading and column guessing;
   - segment rules;
   - photo extraction, with the Anthropic client mocked so no real API calls are made or paid for.
4. **Convert the existing 41 HTTP tests** into integration tests on the new setup.
5. **Frontend unit tests** with Jest and React Testing Library, which come with the current build tools:
   - login and sign-up forms;
   - customer form validation;
   - CSV column mapping;
   - the workspace-versus-demo switch.
   - The API is mocked in these tests.
6. **End-to-end tests:** move the Playwright browser checks used during development into the repo (`frontend/e2e/`). They run against the local stack with a seeded test database.
7. **CI with GitHub Actions** on every push and pull request:
   - backend tests, with a PostgreSQL service container;
   - frontend unit tests;
   - a production build of the frontend;
   - end-to-end tests, at least on pull requests to `main`.
8. **Developer convenience:**
   - one command to start everything locally;
   - seed data for local testing;
   - a README covering setup (Poetry, Docker, the Avast certificate workaround).

**Done when:** a fresh clone can run `docker compose up`, `pytest` and `yarn test` and everything passes, and the same runs in CI.

## Phase 1: Accounts and team

1. **Email in development:** add Mailpit to `docker-compose.yml`. It catches every email the app sends locally in a web inbox, so nothing reaches real people.
2. **Email verification** on sign-up.
3. **Forgot password** with a single-use, expiring link.
4. **Login rate limiting**, per email address and per IP address.
5. **Staff accounts:** invite by email, with owner, manager and staff roles; owners can remove staff.
6. **Session revocation:** sign out everywhere, and automatically when a staff member is removed.
7. **Outlets:** add, rename and archive outlets in Settings.

## Adaptive POS importer (built October 2026; needs checking against real exports)

Every POS exports a different layout, so the importer adapts to the file rather than asking restaurants to reformat it:

- **Recognises columns from their values as well as their names:** dates, money, phone numbers, emails, IDs. Day/month order is detected from the data.
- **Handles different row shapes:**
  - skips title rows above the header and total rows below the data;
  - recognises line-item exports (one row per item) and groups them into bills.
- **AI fallback:** proposes a mapping for unfamiliar layouts from the column names plus masked sample rows. Only on when an Anthropic API key is set.
- **Preview before saving:** shows the interpreted values and the rows that won't import, before anything is committed.
- **Remembers each export layout**, so the next upload from the same POS maps itself.
- **Keeps raw rows** in staging, so data can be reprocessed later.
- **Recognises customers by phone, email or the POS's own customer ID**, and catches duplicates even without a bill number.
- **Reads CSV and Excel files.**
- Real exports from Singapore POS systems are still needed, to check it against ground truth and to ship built-in layouts.

## Phase 2: Capturing customers

The CRM is only as good as the identities it captures, since most POS bills don't record who paid.

1. **Customer sign-up page**, one per business or outlet:
   - opened from a QR code at the table or counter;
   - collects phone, name, birthday and marketing consent, recording the exact wording shown as evidence;
   - works on mobile without an app.
2. **Printable QR codes** for each outlet.
3. **Import customers from CSV**, for lists exported from other systems.
4. **A quick counter screen** for staff: type a phone number and bill amount to record a visit in a few seconds.
5. **More capture methods** (details in TODO.md, section 2): WhatsApp opt-in, digital stamp card, receipt claim, delivery bag inserts, feedback QR, and later guest WiFi sign-up.
6. **Make photo reading work for real** by adding the API key. Test it with real Z-reports and receipts, and decide on the model (Opus 5.5, or the cheaper Sonnet 5.5).

## Phase 3: Real dashboard

1. **Home:**
   - revenue and visits over time, from imported bills and day totals;
   - new versus returning customers;
   - outlet and date filters on real data.
2. **Customer insight:**
   - churn and at-risk lists;
   - lifetime value;
   - visit frequency;
   - segment thresholds each restaurant can set.
3. **Analytics module goes live** with the reports above.

## Phase 4: Marketing

1. **Campaigns:** choose a segment, an offer and a channel. Before sending, only customers with current consent for that channel are included (PDPA).
2. **Vouchers:**
   - unique codes, issued per campaign;
   - redeemed at the counter screen, which records the bill amount;
   - one redemption per code, enforced by the database.
3. **WhatsApp** through Meta's WhatsApp Business Platform: approved message templates, sending, delivery and read status.
4. **Email and SMS** campaigns. SMS includes the Do Not Call Registry check.
5. **Ready-made campaigns:** win-back, birthday, quiet hours, VIP thank-you, welcome offer.
6. **Measuring results** (details in TODO.md, section 4):
   - revenue from redemptions with the bill amount;
   - before-and-after from POS data;
   - **control groups** to prove the campaign caused the visits;
   - costs, return, and an automatic **monthly results report** for the owner (which also serves as the agency client report).

## Phase 5: Ads and attribution

1. **Ad spend import:** Meta and Google Ads daily spend, impressions and clicks. Start with a CSV upload, then connect their APIs.
2. **Acquisition tracking:** which channel or campaign each new customer came from (sign-up links with source tags, voucher codes).
3. **Return-on-spend dashboard:** cost per new customer, and revenue per channel and campaign.

## Phase 6: POS integrations

1. Follow up the integration requests collected in the POS tab. Contact AZ Digital (VIVIPOS) and Qashier about data access.
2. **Xero daily-sales connector:** works for any POS that already syncs to Xero.
3. **First direct POS connector**, for whichever POS the early customers use most. Square has a public API if any of them use it.
4. **Parked:** menu, recipes and inventory reminders (TODO.md, section 5) come back only if owners ask for them. QR ordering is not planned.

## Phase 7: Production on Google Cloud

Follow the hosting section of [GO_LIVE.md](GO_LIVE.md). In order:

1. **Containers:** a Dockerfile for the backend, and the frontend production build.
2. **Staging environment first:**
   - Cloud SQL for PostgreSQL 17, Cloud Run and Firebase Hosting, all in `asia-southeast1`;
   - Secret Manager for secrets;
   - a budget alert.
3. **CI/CD:** merging to `main` deploys to staging automatically, including running `alembic upgrade head`. Deploying to production needs a manual approval.
4. **Production go-live checks:**
   - everything in GO_LIVE.md is ticked off: security, PDPA, email domain, backups with a tested restore, monitoring;
   - the end-to-end tests pass against staging.
5. **Launch** to the first restaurants, then iterate.

---

## Open decisions

- **Photo reading:** model and budget per business, once tested on real photos.
- **WhatsApp:** connect Meta's platform directly, or go through a provider (simpler set-up, higher per-message cost).
- **Pricing and plans:** needed before Phase 4, since messaging has real per-message costs.
- **Mobile:** whether staff need an installable mobile app, or whether a mobile web page (with a home-screen shortcut) is enough for the counter screen.
