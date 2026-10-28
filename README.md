# CINEX360

CINEX360 is a mobile-first marketing co-pilot for a restaurant or café with one outlet (multi-outlet can come later). It does **not** replace the POS. It will sit on top of the POS the restaurant already uses: diagnosis, content, reviews, diner CRM and WhatsApp win-backs, and nothing goes out until the owner approves it.

Nothing in this repo is live. No Meta, WhatsApp, Google or POS call is made.

The public marketing site from the earlier generated project is still at `/`. The owner product for MVP 1 is at `/app`.

## Sprint 1

Sprint 1 is the foundation from the MVP 1 spec.

| ID | What you can do in this build |
| --- | --- |
| F1 | Sign up, log in, log out, and reset access on mobile web. One account creates one outlet. Later data is stored with `outlet_id`. |
| F2 | Per-outlet market config: country, currency, time zone, language, tone, date order, festival set, POS connector, WhatsApp rate. India and Singapore are starter presets in JSON, not code branches. |
| F3 | Short onboarding interview. Any question can be skipped. A menu upload is shown for confirmation before it is saved. Skipped answers show on Today as evidence gaps. |
| F6 | CSV upload for POS bills, with a column mapping saved per outlet. Uploading the same bills again does not double-count. Raw phone numbers are stored only when a consent basis is set. |
| F16 | Advisor or Co-pilot mode, emergency pause, discount cap, blocked phrases, posting hours, and an audit log. The executor gate blocks sends. No channel is connected yet, so the gate is exercised from Settings on a sample draft. |

Screens that belong to later sprints are in the nav as stubs: Calendar (shows the configured festival list only), Content, Diners, Reviews, Results. Today shows the evidence gaps and does not yet show a Growth Score or the three morning actions.

## Run locally

You need Node 18+ and Python 3.12. MongoDB is optional.

```bash
# API
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-sprint1.txt
uvicorn server:app --reload --port 8000
```

```bash
# Web
cd frontend
yarn install
yarn start
```

Open [http://localhost:3000/app/signup](http://localhost:3000/app/signup) on a phone-sized window. The marketing site stays at [http://localhost:3000/](http://localhost:3000/).

No `.env` file is required. Defaults are a JSON file store in `backend/var`, local auth, and stubs for every integration. Copy `.env.example` to `backend/.env` and `frontend/.env.example` to `frontend/.env` when you want to change that. API docs are at [http://localhost:8000/docs](http://localhost:8000/docs).

To use MongoDB instead of JSON files, set `MONGO_URL` and `DB_NAME`. That is the database the original marketing site used. Lead capture (`POST /api/leads`) uses whichever store is active.

### A short click-through

1. Create an outlet. You land on Today. Currency is blank on purpose.
2. Open Setup. Pick a market preset and walk the questions. Skip one, such as average bill.
3. On the menu step, upload a text file (`Dish, 120` per line) or type dishes, then **Confirm menu**. The list is not saved before that.
4. Upload `backend/fixtures/sample_pos_export.csv` (also linked from the upload step). Import it twice and check that the second time adds nothing.
5. Today lists the skipped question as missing evidence.
6. Settings: switch the other market preset and confirm the currency, time zone, festivals, POS list and WhatsApp rate all change. Pause, switch to Advisor, and use the executor gate. The audit log records who did it.

## Tests

```bash
cd backend
source .venv/bin/activate
pytest
```

`backend/tests/test_leads.py` calls the old Emergent preview URL. It is skipped unless `RUN_REMOTE_LEAD_TESTS=1`.

## What is stubbed

| System | Behaviour |
| --- | --- |
| Auth | `AUTH_PROVIDER=local` hashes passwords in this app. The spec asks for a managed provider once one is chosen. Password reset is written to `backend/var/email_outbox.json` and, in local dev, shown on screen. No email is sent. |
| Instagram / Meta | Status endpoint only. No login, no publish. |
| WhatsApp | Status endpoint only. No Embedded Signup, no messages. |
| Google Business Profile | Status endpoint only. No reviews, no replies. |
| Live POS | Petpooja, Restroworks and Eats365 can be saved as the outlet’s intended connector. They do not sync. CSV works. |
| Menu photos and the LLM | A photo or an unreadable PDF returns an empty suggestion. Text and CSV menus use a small parser. The owner confirms either way. |
| Email | Log-only outbox. |

Filling in `META_APP_ID`, `WHATSAPP_TOKEN`, `GOOGLE_CLIENT_ID`, `POS_API_KEY` or `LLM_API_KEY` does not turn the stubs on. Sprint 1 does not call those APIs.

## Where market config lives

Edit JSON, not Python or JavaScript:

- `backend/app/data/market_presets.json` — add a country by adding a preset
- `backend/app/data/festival_sets.json` — festival and public-holiday lists
- `backend/app/data/rate_cards.json` — WhatsApp rates with an effective date
- `backend/app/data/pos_connectors.json` — which connectors a country may pick (`*` means every country; CSV uses that)
- `backend/app/data/column_synonyms.json` — POS export header names
- `backend/app/data/onboarding_options.json` — goals and the “what this gap limits” sentences
- `backend/app/data/guardrail_policy.json` — phrases a draft may never contain

The rate lookup uses the latest card whose `effective_from` is on or before the outlet’s local date. If there is no card, the UI says so. It does not borrow another country’s rate.

Slash dates in a CSV (`01/10/2026`) are read with the outlet’s `date_order`. ISO dates (`2026-10-01`) always work. If date order is unset, slash dates are rejected instead of guessed.

## Safety rules (F16)

`backend/app/services/executor.py` is the gate later sprints must call before a post, reply or send.

- Advisor mode never executes.
- Pause never executes.
- Execute requires an earlier Approve for the same item.
- Drafts are checked against the product phrase list, the owner’s lists, and the max discount.
- The decision endpoint records the attempt in the audit log and does not talk to Instagram, Google or WhatsApp.

## What was already in the repo

Kept: React (CRA, Craco, Tailwind), FastAPI, the marketing site, the simulated `/demo`, and `POST /api/leads`.

Replaced: `backend/server.py` used to connect to MongoDB at import and crash without `MONGO_URL`. It is now a thin entrypoint. The lead routes behave as before.

Not used for the product: the demo’s POS, orders, and Singapore-dollar formatting. That demo is a simulated all-in-one product from the generated site. MVP 1 does not build a POS. Those modules are still there so the marketing pages keep working.

`GET /api/leads` is still unauthenticated, as it was. Do not deploy this API publicly until that is closed.

## Open questions

For Abhishek:

- Pilot market: India or Singapore. Presets exist for both; neither is the default.
- First live POS, if any: Petpooja, Restroworks, or Eats365. CSV works either way.
- Which BSP for WhatsApp Embedded Signup, and whether owners keep the WhatsApp Business app (coexistence).
- Pricing, and whether Meta message charges stay on the restaurant’s own account.
- Which legal entity owns CINEX360 for Meta verification.
- Is the staff role (F18) in MVP 1?

For Ayushi:

- Which managed auth provider should replace `AUTH_PROVIDER=local` (Clerk, Supabase, or something else)?
- We need a real sample export from each pilot POS so `column_synonyms.json` can grow. The sample in `backend/fixtures/` is generic.
- Decimal commas (`1.240,50`) are not parsed. Say if a pilot market needs that, and it should become outlet config too.
- Festival dates marked “subject to confirmation” in `festival_sets.json` should be checked before a pilot relies on them.
- Default mode is Co-pilot. Advisor is one tap away in Settings.
