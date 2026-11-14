# Cinex360 to-do list

Planned features, grouped by goal, with the questions to settle. **Status 27 October 2026: everything below is built and tested locally** (unit, integration and browser tests). Ticked items note how they were done. What still needs outside accounts (WhatsApp Business, an SMS provider, an inbound email service) or real-world checking is marked **Needs**. Until those accounts are connected, WhatsApp and SMS messages are recorded in the message log instead of being sent. The overall phase order is in [ROADMAP.md](ROADMAP.md), and pre-launch requirements are in [GO_LIVE.md](GO_LIVE.md).

**Product focus:** a marketing and customer-growth app for small restaurants. It captures customer data the restaurant has no way to collect today, brings customers back with campaigns, and **proves the revenue it earns**. Cinex360 works alongside the restaurant's existing POS: it reads POS data, but doesn't do ordering, kitchen or payments.

---

## 1. POS sales data (an input, kept light)

**Already built:** CSV/Excel import of POS exports (adaptive to any layout), photo reading of reports (needs an API key), and typed-in day totals.

- [x] **Counter screen:** staff type a phone number and the bill amount after a sale, so the customer's visit is recorded as it happens. Works on a tablet or phone at the counter. Also used for voucher redemption (section 4b). *Workspace → Counter, available to staff too.*
- [x] **Link a bill to a customer afterwards (receipt claim):** the customer enters the bill number from their receipt, and the anonymous bill already imported from the POS is attached to them, with its exact amount. */claim/<slug>; bills claimed before they're imported are linked when the import arrives.*
- [x] **Scheduled imports:** pick up a POS export automatically (emailed report or shared folder) instead of uploading by hand. *POS → Automatic: a file link fetched daily, or a private address the POS emails reports to; both use the layout saved on the first manual import. **Needs** an inbound email service (Postmark, Mailgun…) for the email route.*
- [x] **Direct POS integrations**, only where the POS offers an API. See POS → Integrations requests. *Square connector built (payments API, daily). Others are still collected as requests. **Needs** a real Square account to test against.*

**Questions to settle**
- Which POS systems do the first restaurants use? Real export files are needed to test against.

## 2. Customer capture with QR codes

**Goal:** small restaurants have no way to collect customer details today, so give customers a reason to scan and share their number. Everything here feeds the same CRM. **QR ordering is not planned:** it was only an idea for capturing data, and the methods below do that without the kitchen, payment and POS problems ordering brings.

### 2a. "10% off your next visit" (build first)
- [x] **Sign-up page** per business or outlet: phone, name, birthday (optional) and marketing consent, with the exact wording recorded. */join/<slug>; consent boxes start unticked; the wording is editable in Capture.*
- [x] **WhatsApp option (lowest effort for the customer):** the QR code opens WhatsApp with a pre-written message ("Hi, I'd like my 10% voucher"). The customer taps Send and the voucher comes back in the chat, so the phone number and opt-in arrive with no form to fill in. Needs the WhatsApp Business Platform. *Webhook built (signature checked; "STOP" opts out). **Needs** a WhatsApp Business number on Meta's Cloud API.*
- [x] **Voucher issued automatically:** by WhatsApp, SMS or email, or shown on screen. *Each voucher also has its own page (/v/<token>) with a QR code.*
- [x] **Voucher rules:** expiry date, one use per customer, minimum spend, which outlets. *Also days and hours, for quiet-hours offers.*
- [x] **Sign-up source recorded** for each customer (table card, receipt, delivery bag, WiFi…), so each placement's results can be compared. *Plus a tag on links (?ref=ig_oct) for ads and posts.*

### 2b. Digital stamp card
- [x] **Scan at each visit to collect a stamp**, e.g. "6th coffee free". Turns one-off sign-ups into real visit history, which the segments and win-back campaigns depend on.
- [x] **Abuse protection:** one stamp per visit, using a code that changes daily at the counter or a staff confirmation. *One stamp a day; the 4-digit daily code is on the Counter screen; wrong guesses are rate-limited.*
- [x] **Reward redemption** recorded like a voucher, with the bill amount.

### 2c. More placements for the same sign-up
- [x] **Receipt QR:** the customer enters the bill number to earn a reward, which also links the imported POS bill to them (see section 1, receipt claim). *The reward is a stamp.*
- [x] **Delivery bag insert:** "Order direct next time, 10% off". Captures delivery customers whom GrabFood and foodpanda hide from the restaurant.
- [x] **Feedback QR:** "How was your meal?", with a small reward for leaving a phone number. Never reward Google reviews, which breaks Google's rules; private feedback is fine. *At most one reward per customer every 30 days.*
- [x] **Printable materials:** table cards, counter stands, receipt QR codes and delivery inserts, one design per placement. *An A6 print-ready card per placement in Capture → QR codes. A designer may want to restyle them.*

## 3. Guest WiFi sign-up (captive portal)

- [x] **WiFi login page:** guests connecting to the restaurant's WiFi see a Cinex360 page asking for a phone number or email, name and consent before they get access. */wifi/<slug>; marketing consent is a separate, optional tick.*
- [x] **Customer created or recognised:** each login becomes a visit for that customer, which also counts visits without a POS bill. *One WiFi visit per customer per day.*
- [x] **Router or access-point integration:** support the captive-portal ("splash page") feature of common business WiFi systems. *UniFi and TP-Link Omada controller APIs, plus a generic grant URL (OpenNDS, MikroTik…). **Needs** testing on real equipment.*
- [x] **Setup guide** for restaurants, per supported WiFi brand. *In Capture → WiFi, with a connection test.*
- [x] **Abuse protection:** check the phone number by one-time code (OTP), and limit repeated sign-ups. *6-digit code by SMS or email, valid 10 minutes, 5 tries; per-IP and per-number limits. **Needs** an SMS provider for phone codes (email codes work now).*

**Questions to settle**
- **Which WiFi equipment do target restaurants use?** Ubiquiti UniFi, TP-Link Omada, Cisco Meraki, Aruba Instant On and similar business systems support external splash pages. Basic consumer routers usually don't, so those restaurants may need a supported access point.
- **OTP cost:** checking phone numbers by SMS costs money per message, so decide who pays.
- **PDPA:** the WiFi sign-up must make clear what the data is used for, with marketing consent separate from WiFi access.

## 4. Campaigns and measuring results

**Goal:** show the owner, in money, what Cinex360 (and your agency) earned them. That is what keeps them subscribed. The proof comes from four sources, from most direct to broadest.

### 4a. Campaigns
- [x] **Ready-made campaigns** small owners can switch on in a minute:
  - win-back after X days without a visit;
  - birthday offer;
  - quiet-hours offer (e.g. weekday afternoons);
  - thank-you to VIPs;
  - welcome offer after sign-up.
- [x] **Channels:** WhatsApp (approved templates), SMS and email. Only customers with current consent for that channel are included. *Opt-out line on every message; email unsubscribe link; at most one campaign message per customer every 3 days. **Needs** approved WhatsApp templates and an SMS provider.*
- [x] **A unique code per campaign** (and per customer where possible), so every redemption is tied to the campaign that caused it. *A unique code per customer.*
- [x] **Automatic sending** once switched on (e.g. win-back runs every day for newly at-risk customers). *Daily, 10am to 8pm Singapore time, with a per-campaign cooldown.*

### 4b. Direct revenue: redemptions with the bill amount
- [x] **Fast redemption at the counter:** staff scan the customer's voucher QR code or type the code, then enter the bill amount. It should take about 5 seconds, using big buttons on a phone or tablet. *Camera scanning where the browser supports it (Chrome/Edge on Android); typing works everywhere.*
- [x] **Redemption recorded as a visit** with amount, campaign and customer, giving revenue per campaign. For example: "Win-back: 47 customers came back and spent S$2,310."
- [x] **Unredeemed and expired vouchers** tracked, giving each campaign's redemption rate.

### 4c. POS data: per-customer spend and before-and-after
- [x] **Receipt matching** (section 1): linked bills give real spend per customer, visit frequency and lifetime value.
- [x] **Before-and-after comparison** from POS imports and day totals. For example: "Tuesday afternoons averaged S$420 before the quiet-hours campaign, S$610 in the 4 weeks after." *Analytics → Before & after, by date or by campaign (using its voucher's days and hours).*
- [x] **Matching by phone number:** where POS bills include a phone number, campaign recipients who came back are found automatically.

### 4d. Control groups: proof the marketing caused the visits
- [x] **Hold back a random share** (e.g. 10%) of each campaign's audience, who don't get the message. *Only with 20+ eligible customers; below that everyone gets it, and the report says so.*
- [x] **Compare return rates after X days.** For example: "18% of customers who got the offer came back, against 6% of those who didn't." The difference is the campaign's real effect, excluding regulars who would have come anyway.
- [x] **Extra visits and revenue caused** by the campaign, worked out from that difference and shown in the report. *With a 95% range, so small tests are flagged as possibly chance.*

### 4e. Costs and return
- [x] **Campaign cost tracked:** message fees (WhatsApp/SMS) and the value of discounts given. *Per-message costs are set in MESSAGE_COST_*; check them against real provider rates.*
- [x] **Ad spend** (Meta and Google, from the Ads module) against new customers captured through tagged links and QR codes, giving cost per new customer and their later spend. *From CSV exports or typed in; direct ad-account connections are still to do.*
- [x] **Return per campaign and overall:** revenue caused ÷ cost.

### 4f. Monthly results report
- [x] **One page per month for the owner:**
  - new customers captured, by source;
  - customers brought back;
  - revenue from redemptions;
  - extra visits caused (from control groups);
  - costs;
  - **overall return**.
- [x] **Sent automatically** by email or WhatsApp, and viewable in the app. The same report doubles as your agency's monthly client report. *Analytics → Monthly report; emailed on the 1st to owners and any extra addresses (e.g. the agency).*

**Questions to settle**
- **Staff habits:** redemption must be recorded at the counter, or revenue can't be credited to campaigns. Test the counter flow with real staff during busy service.
- **Control group size:** smaller restaurants have small audiences. Decide the minimum audience before a control group is used, and explain the uncertainty plainly in the report.

## 5. Menu, recipes and inventory reminders (parked)

**Status:** built as an optional module (Workspace → Inventory) at your request, although the plan was to wait until owners asked for it. Usage from recipes is an estimate; the app says so and prompts regular counts.

### 5a. Menu
- [x] **Upload the menu:** dishes, categories and prices. Use CSV or Excel (the same adaptive importer approach) or typed entry, and optionally a photo of a printed menu read by AI. *The photo route **needs** the Anthropic API key.*
- [x] **Match POS item names to menu dishes**, since names in POS exports may differ ("Laksa (L)" vs "Laksa"). *Unmatched names are listed with a suggested dish; linking one adds an alias.*

### 5b. Recipes (ingredients per dish)
- [x] **Ingredient list:** name, unit (g, kg, ml, L, pieces), supplier (optional), cost (optional).
- [x] **Recipe for each dish:** which ingredients go into it and how much, e.g. Laksa = 120 g noodles + 80 g prawns + 300 ml broth. *Shows the cost per portion and food cost %.*
- [x] **Unit conversions** (kg ↔ g, L ↔ ml) and an optional wastage or yield percentage per ingredient.
- [x] **Bulk upload of recipes** by spreadsheet, as entering many dishes by hand is slow.

### 5c. Stock levels
- [x] **Current stock per ingredient** and per outlet, from an opening stock count.
- [x] **Deliveries received** add stock (typed in, or a photo of the supplier's invoice later). *Typed in; reading supplier invoices from photos is still to do.*
- [x] **Regular stock counts** to correct drift. Calculated stock always drifts from reality through wastage, portioning and mistakes, so counts are essential.
- [x] **Reorder settings per ingredient:** minimum level (reorder point), and supplier lead time in days. *Also pack size, so orders round up to whole packs.*

### 5d. Working out what has been used: three ways, from most to least accurate
- [x] **Per sale:** every dish sold (from the counter screen or a POS integration) deducts its recipe's ingredients straight away. *Done for item-level POS imports as they arrive. The counter screen and Square record bill totals without items, so they don't deduct stock.*
- [x] **End of day:** the restaurant uploads POS data with items sold (item-level export), and the day's usage is calculated from the recipes. *Same mechanism as per sale; undoing an import puts the stock back.*
- [x] **Average sales, no daily data:** the owner gives typical sales ("about 40 Laksa a day, more on weekends"). Usage is estimated from those averages and the recipes, with no need to upload anything daily. Stock counts and deliveries keep it honest.

### 5e. Reorder reminders
- [x] **Forecast:** days of stock left per ingredient, from recent usage or the averages in 5d.
- [x] **Reminder** when stock will run out within the supplier's lead time (plus a safety margin), or falls below the reorder point.
- [x] **Suggested order quantity** per ingredient, grouped by supplier.
- [x] **Delivery of reminders:** in the app, plus a WhatsApp or email summary (e.g. every morning). *Email to owners and managers each morning, optional WhatsApp.*
- [x] Later: **send the order to the supplier** directly from the reminder. *Emails the supplier, with a copy to the sender.*

**Questions to settle**
- **Do target POS systems export item-level sales?** It decides how many restaurants can use the end-of-day method; the others use averages.
- **Accuracy expectations:** usage calculated from recipes and averages is an estimate. Make it clear in the app, and prompt regular stock counts.
- **Scope:** ingredients only at first, or packaging and drinks too?

---

## Build order suggestion (for discussion)

0. **Validate first:** talk to 10–15 small restaurant owners (agency clients first) about how they get customers back today, what they would pay, and which POS they use. Collect real export files.
1. **2a + 4b: "10% off your next visit" sign-up (with WhatsApp option), vouchers, and fast redemption with the bill amount.** This builds the customer list and gives the first revenue proof straight away.
2. **4a + 4f: Ready-made campaigns and the monthly results report.** Shows owners the money from month one.
3. **2b: Digital stamp card.** Turns sign-ups into visit history, which the win-back campaigns need.
4. **4d + 4e: Control groups, costs and return.** Turns "revenue from redemptions" into "revenue the marketing caused".
5. **1 + 2c + 4c: Counter screen, receipt claim, delivery bag insert and POS before-and-after.** Links POS bills and delivery orders to customers.
6. **3: WiFi sign-up**, once we know which WiFi equipment the first restaurants have.
7. **5: Menu, recipes and stock reminders:** parked unless owners ask for it.

Note: the Orders, Menu and Inventory modules were removed from the app in the October 2026 scope cleanup. QR ordering is not planned.
