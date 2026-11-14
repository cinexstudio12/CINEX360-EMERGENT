# Cinex360 MVP plan (F1–F19)

Review of the MVP feature list (F1–F19), checked against what's already built and against the platform rules
(Meta, Google, WhatsApp, PDPA). Written 31 October 2026.

**In short:** 6 features are built or nearly built. The rest is buildable, but **8 of the 16 "Must" features can't go
live until Meta or Google approve us**. Those approvals take weeks and need a live website and privacy policy, so they
should start this week. The list also has a few dependency mistakes, some effort estimates that are too low, and a
missing piece: content needs photos.

## Status (1 November 2026)

**Built and tested locally (Phases 1 and 2):** F2 market settings (Singapore, MOM holidays 2026–27), F3 onboarding interview,
F8 Growth Score, F9 Today (approve / edit / skip, Co-pilot auto-approval), F10 calendar, F11 content drafts with "post it
yourself" until Instagram is approved, F13 review replies (paste reviews in until Google is approved), F16 Advisor/Co-pilot
modes, guardrails and activity log, F19 in-app notifications and a morning email, F20 photo library (upload, free quick fix,
AI enhance and AI generate), F21 credits (20 a month; admins can add more). The workspace is now organised as Today,
Calendar, Content, Diners, Reviews, Results and Settings, with POS data, Inventory and Integrations under "More tools".

**Works without keys, better with them:** without an Anthropic key, captions and replies use simple templates (labelled
"template"); without an image-service key, AI enhance and generate are switched off (quick fix still works).

**Still waiting on approvals (Phase 3):** F4 Instagram, F5 Google Business Profile, F14 WhatsApp Embedded Signup.

---

## 1. Issues found

### Blocking

**1.1 External approvals gate half the Musts.**
- Instagram publishing for restaurants we don't own needs Meta's **Advanced Access, which requires App Review and
  Business Verification**. App Review commonly takes 2–4 weeks (anecdotal).
- The Google Business Profile API isn't public: **access must be requested and is reviewed within about 14 days**.
  Until it's approved, the quota is 0 and calls fail.
- Letting each restaurant connect its own WhatsApp number (Embedded Signup) needs **Meta Tech Provider status, or a
  WhatsApp partner (BSP)**, plus Business Verification.

Through the dependencies, this blocks F4, F5, F11, F13, F14 and F15's live sending, and the full versions of F8 and F9.
**Action:** apply now (section 3, Phase 0). Every application needs `cinex360.com` live with a privacy policy, a
registered company, and a screencast of the working feature.

**1.2 Content needs photos, and the list has no source for them (F11).** Instagram posts must include an image or video,
and the publishing API fetches it from a public link. Decided 31 October: a **media library with credit-based AI
images** (section 1.14). Owners upload their own photos and can have them **enhanced**, or **generate** images from a
description. Claude writes the prompt; an image model draws it.

**1.3 The dependencies need correcting.**

| Feature | As listed | Should be | Why |
|---|---|---|---|
| F12 QR capture | depends on F14 | **None** (only the WhatsApp opt-in variant needs F14) | QR sign-up works without WhatsApp; it's already built that way |
| F16 Modes / guardrails | nothing depends on it | **F9, F11, F13, F15 depend on F16** | Guardrails decide what can be posted or sent without approval. They must exist before anything posts or sends |
| F9 Today | F8, F10, F13, F12 | add **F11, F16**; works with **whatever is connected** | Approving content is a Today action. Today mustn't stay empty while Google approval is pending |
| F8 Growth Score | hard needs F4, F5 | **Soft**: score what's connected, show the rest as "not connected" | Otherwise nobody has a score until both approvals land |
| F17 Results | F6 or F7, F15 | add **F12** (and the counter) | Visits and voucher redemptions come from capture and the counter screen |
| F19 Notifications | F9 | also **F4, F5, F14** | Owners must be told when a connection expires or a post fails |

### Important

**1.4 Some effort estimates are too low.**

| Feature | Listed | More realistic | Why |
|---|---|---|---|
| F14 WhatsApp Embedded Signup | M | **L** | Partner onboarding, a WhatsApp account per restaurant, message templates and their approval, billing, webhooks |
| F11 AI content + publish | M | **L** | Drafting, media, scheduling, the publishing API, retries, expiring tokens |
| F8 Growth Score | M | M, **plus design work first** | The formula isn't defined yet (1.6) |
| F2 Market configuration | S | **S only for Singapore**; M for more countries | Currency, timezone, phone format, festivals and language per country |
| F13 Review replies | S | **M** | Syncing reviews, drafting, guardrails, posting the reply |

**1.5 WhatsApp costs and limits (F14/F15).**
- A marketing message to a Singapore number costs about **S$0.09**. It's charged by the recipient's country code.
  Utility messages cost about S$0.015–0.02 (sources disagree).
- Marketing messages need **pre-approved templates**.
- Meta also limits how many marketing messages each person receives, so not every win-back message gets delivered.
- **Who pays**, the restaurant or us, has to be in the pricing.

**1.6 The Growth Score (F8) isn't defined yet.** A single number with "evidence" has to be explainable, or owners won't
trust it. It also has to work for a new restaurant with little data. It needs:
- a written formula: components, weights, and a confidence level per component;
- a "not enough data yet" state;
- each point linked to the action that raises it (which then feeds Today).

**1.7 "Local-event aware" calendar (F10).** There's no reliable data feed of neighbourhood events. Realistic scope for
the MVP:
- Singapore public holidays and festivals (Chinese New Year, Hari Raya, Deepavali, Christmas, Mid-Autumn, National Day,
  Valentine's Day, Mother's and Father's Day, 11.11, school holidays), curated by us each year;
- events the owner adds;
- the restaurant's own quiet days, from POS data.

**1.8 Instagram can't prove revenue.**
- Before/after (F17) can't link revenue to an Instagram post.
- Content should be measured by reach and engagement, which needs the **insights permission**
  (`instagram_business_manage_insights`). It isn't in the list, so add it to the same App Review.
- Revenue is credited only through vouchers, QR sign-ups and WhatsApp, which is already built.

**1.9 Connections expire.** Instagram tokens have to be refreshed, and Google access can be revoked. Each connection
needs a status (connected / needs reconnecting / failed), and the owner needs to be told (F19).

**1.10 Singapore PDPA.**
- Singapore's Do Not Call rules **apply to WhatsApp messages sent to Singapore numbers**.
- Sending is allowed when we hold the person's clear consent. The consent log (F12) already records the exact wording,
  time and channel, and every message includes an opt-out ("STOP").
- Keep it that way: no marketing to anyone without recorded consent.

### Conflicts with what's already built

**1.11 Social, reviews and AI were removed in the October cleanup.** This list brings all three back. That's a change
of direction to confirm.

**1.12 The screens differ.** The list has 7 screens (Onboarding, Today, Calendar, Content, Diners, Reviews, Results)
plus Settings; the app has 12 modules today.
- **Counter isn't in the list, but F17 depends on it**: voucher redemptions with the bill amount are what prove
  revenue. It should live inside Diners.
- Ads, Inventory, POS and Integrations should be **hidden behind settings, not deleted**.

**1.13 Single outlet (F1) and staff role (F18).** Multiple outlets and three roles (owner, manager, staff) are already
built. Hide the outlet options for single-outlet restaurants; no rework needed.

**1.14 AI images and credits (new).**
- **Enhance an uploaded photo:** lighting, colour, sharpness, background clean-up, crop and format for Instagram.
  **The dish itself must not change** (portion, toppings, ingredients): a bigger or different dish than the one served
  would mislead diners. The enhancement instructions say so, and the owner sees before and after before approving.
- **Generate from a description:** the owner describes the picture; Claude turns it into a detailed image prompt; an
  image model makes the picture. Best for festival backgrounds, ambience and promotional graphics.
  - A generated picture presented as a real dish is the risky case. It's marked "AI-generated" in the app, the owner
    confirms it before it's posted, and Instagram's AI label is applied where Meta requires it.
- **Claude doesn't make images**, so this needs an image model provider (e.g. OpenAI's image model, Google's Gemini image
  model, or Flux). That's a separate API key and cost per image. Choose one on price and food quality (decision 10).
- **Credits:**
  - one balance per restaurant, with a monthly allowance from the plan, plus top-ups;
  - an append-only ledger, so every use is visible to the owner and to agency staff;
  - credits are held when a job starts and refunded if it fails;
  - low-balance notifications.
  - **Starting prices, to check against real provider costs:** enhance = 1 credit, generate = 3 credits, caption or
    reply drafts free (or 1 credit per batch).
  - WhatsApp messages can be charged from the same balance (answers 1.5).
- **Storage:** photos and their versions (original, enhanced) need file storage: Oracle Object Storage (free allowance)
  or a disk volume on the server. It's also needed because Instagram fetches images from a public link.

### Missing from the list

| Missing | Why it matters |
|---|---|
| **Media library + AI images + credits** | Needed for F11; credit-based enhancement and generation (1.14) |
| **Agency access** | You run an agency. Your staff will manage many restaurants, but today one login belongs to one restaurant. You need one login across clients, with access granted per client |
| **WhatsApp template management** | Templates must be created and approved before F15 can send |
| **Billing and plans** | Plans with monthly credits and top-up payments (e.g. Stripe), covering AI images and messages |
| **AI budget per restaurant** | Covered by credits (1.14): no credits, no paid AI calls |
| **Content language** | English only, or Chinese and Malay too? |
| **PDPA requests** | Exporting or deleting one diner's data on request (on the launch checklist) |

---

## 2. Revised feature table

Status: ✅ built · 🟡 partly built · ⬜ not built. "Gate" is an outside approval needed before it can go live.

| ID | Feature | Status today | Effort left | Depends on (corrected) | Gate |
|---|---|---|---|---|---|
| F1 | Auth + single-outlet account | ✅ | S (hide outlet options) | — | — |
| F2 | Market configuration | 🟡 Singapore hard-coded | S (Singapore only) | F1 | — |
| F3 | 5-minute onboarding interview | ⬜ | S | F1, F2 | — |
| F4 | Connect Instagram | ⬜ | M | F1 | Meta App Review + Business Verification |
| F5 | Connect Google Business Profile | ⬜ | M | F1 | GBP API access |
| F6 | POS CSV upload | ✅ | — | F1 | — |
| F7 | POS live connector | 🟡 Square only | M per POS | F6 | Partner credentials |
| F8 | Growth Score with evidence | ⬜ | M | F3, F6, F12; F4/F5 optional | — |
| F9 | Today: 3 actions | ⬜ | M | F8, F10, F16; F11/F13 when available | — |
| F10 | 30-day calendar | ⬜ | S | F2, F3 | — |
| F11 | AI content, publish on approval | ⬜ | **L** | F3, F10, F16, media library, credits; publishing needs F4 | Meta (publishing only) |
| F20 | Media library + AI image enhance/generate | ⬜ | M | F1, F16, F21; image model provider | — |
| F21 | Credits: allowance, top-ups, ledger | ⬜ | M | F1; payments provider for top-ups | — |
| F12 | QR capture + consent log | ✅ | S (move into Diners) | F1 | — |
| F13 | AI review replies | ⬜ | M | F5, F16 | GBP API access |
| F14 | WhatsApp Embedded Signup | 🟡 one shared account | **L** | F1 | Tech Provider or BSP + Business Verification |
| F15 | WhatsApp win-back flow | ✅ (logs until F14) | S | F12, F14, F16, templates | Template approval |
| F16 | Advisor/Co-pilot, guardrails, audit log | ⬜ | S–M | F1 | — |
| F17 | Results: before/after | ✅ | S (new screen) | F6/F7, F12, F15 | — |
| F18 | Staff role | ✅ | — | F1, F16 | — |
| F19 | Owner notifications | 🟡 email only | S | F9, F4, F5, F14 | — |

---

## 3. Plan

Durations are rough and assume one developer (Claude) plus your time for accounts and reviews. They also depend on how
fast Meta and Google respond.

### Phase 0: start the approvals (this week, alongside everything else)
1. Get `cinex360.com` live on Oracle (deployment files are ready, see DEPLOY.md), with a real privacy policy and terms.
   **Every review below asks for them.**
2. Meta Business Verification: company registration documents, website, business email on the domain.
3. Meta app with the Instagram API permissions (`instagram_business_basic`, `instagram_business_content_publish`,
   `instagram_business_manage_insights`), submitted for App Review with a screencast. I'll build the flow first so it
   can be recorded.
4. WhatsApp: decide on **Meta Tech Provider (direct)** or **a partner (BSP)** such as Twilio or 360dialog. A partner is
   faster to start; direct is cheaper per message.
5. Google Business Profile API access request, on the Google Cloud project.
6. Anthropic API key with a monthly spend limit, in `backend/.env.production`.
7. An image model provider account (decision 10), also with a spend limit.

### Phase 1: foundations (about 1–2 weeks, no approvals needed)
- **F16** Advisor / Co-pilot modes, guardrails (max discount, message limits, quiet hours, what needs approval) and the
  audit log. Built first, because everything that posts or sends checks them.
- **F2** Market settings as data (Singapore first: currency, timezone, phone format, festival list).
- **F3** Onboarding interview (cuisine, price range, audience, goals, brand voice, busy and quiet times), stored for AI
  drafting.
- **F10** 30-day calendar: Singapore festivals and public holidays, events the owner adds, quiet days from POS data.
- **New screens:** Today, Calendar, Content, Diners (QR capture, counter, customers, WhatsApp), Reviews, Results,
  Settings. Existing modules move into these or are hidden.
- **F21 Credits** (balance, ledger, hold and refund, monthly allowance; top-up payments can come later, with credits granted
  by admin until then).
- **F20 Media library** (upload photos from a phone, file storage), then **AI enhance and generate**, charged in credits.

### Phase 2: the daily loop (about 2 weeks, works before approvals)
- **F8** Growth Score v1 from what's available (POS, diners, return visits, campaigns, consent rate), with confidence
  levels and "connect Instagram / Google to complete your score".
- **F9** Today: 3 actions a day from the score, the calendar and quiet days, each with Approve / Edit / Skip, all
  recorded in the audit log.
- **F11** AI drafts (captions with chosen photos, festival posts). Until Instagram is approved: "copy and post
  yourself".
- **F13** AI reply drafts. Until Google is approved: owners paste a review in, or the screen waits for the connection.
- **F19** Notifications: email and in-app now; WhatsApp to the owner once F14 is live.
- **F17** Results screen (before/after, campaign return), reusing what's built.

### Phase 3: connect the platforms (as each approval arrives)
- **F4** Connect Instagram, publish approved posts, import insights into Results.
- **F5** Connect Google Business Profile, sync reviews, post approved replies.
- **F14** WhatsApp Embedded Signup; template creation and approval; then **F15** sends for real.
- Connection health and reconnect prompts (1.9).

### Phase 4: later
- **F7** More POS connectors, as partners give access.
- **F18** Staff role tweaks; **agency access** across clients; billing and plans; more countries for F2.

### Definition of done for every feature
Unit, integration and browser tests, as now. Guardrails respected, actions logged in the audit log, nothing posted or
sent without approval unless the owner chose Co-pilot mode for that action.

---

## 4. Decisions needed

1. **Direction:** bring social, reviews and AI content back? (1.11)
2. **Screens:** reorganise into the 7 screens, folding Counter into Diners and hiding the rest? (1.12)
3. **Market:** Singapore only for now? (F2)
4. **WhatsApp route:** Meta Tech Provider (direct) or a partner (BSP), and which one? (1.5)
5. **Who pays for WhatsApp messages and AI usage**, and plan pricing.
6. **Agency access:** do your agency staff need one login across all their client restaurants? (Missing list)
7. **Content language:** English only, or Chinese and Malay too?
8. **Photos:** decided: uploads, AI enhancement that doesn't change the dish, and labelled AI generation, charged in credits (1.14).
9. **Growth Score formula:** I'll draft one for you to review before building F8.
10. **Image model provider** for enhancing and generating (compare price per image and how real the food looks).
11. **Credit prices and plan allowances**, once provider costs are known; and whether WhatsApp messages use the same credits.

---

## Sources
- Meta: [Instagram Platform overview](https://developers.facebook.com/documentation/instagram-platform/overview) (access levels, App Review, Business Verification, permissions)
- Google: [Business Profile API FAQ](https://developers.google.com/my-business/content/faq) (access requests reviewed within 14 days); [quota 0 before allowlisting](https://discuss.google.dev/t/business-profile-api-allowlisting-quota-issue-for-automated-review-replies-across-31-gbp-locations/366695)
- WhatsApp: [Embedded Signup](https://developers.facebook.com/documentation/business-messaging/whatsapp/embedded-signup/overview/), [Meta pricing](https://developers.facebook.com/docs/whatsapp/pricing); Singapore rate estimates from [ChatMaxima](https://chatmaxima.com/whatsapp-api-pricing/singapore/) and [WhAutomate](https://whautomate.com/whatsapp-business-api-pricing-singapore) (vendor figures; check against Meta's rate card)
- PDPA: [PDPC Advisory Guidelines on the DNC Provisions](https://www.pdpc.gov.sg/-/media/Files/PDPC/PDF-Files/Advisory-Guidelines/Advisory-Guidelines-on-the-DNC-Provisions-1-Feb-2021.pdf), [CEA guidance](https://www.cea.gov.sg/about-cea/newsroom-publications/ceanergy-blog/check-do-not-call-registry-before-sending-marketing-messages/)
