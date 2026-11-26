# Go-live checklist

Everything here must be done before Cinex360 is reachable on the internet by real users.
Tick items off as they are completed and add new ones as they come up.

## Accounts & login

- [ ] **Email-sending service**: set up Resend, Postmark or AWS SES (`ap-southeast-1`). Send from our own domain (e.g. `noreply@cinex360.com`) with SPF and DKIM records configured, so mail doesn't land in spam. Email verification and password reset both depend on this.
- [x] **Email verification**: built. Set `REQUIRE_EMAIL_VERIFICATION=true` in production so unverified accounts can't use the workspace.
- [x] **Forgot password**: built (single-use link, only the newest one works).
- [x] **Login rate limiting**: built. Remove the local `LOGIN_MAX_FAILURES_PER_IP=1000` override in production.
- [x] **Session revocation**: built (sign out everywhere; removed staff are signed out).
- [ ] Manual end-to-end test of sign-up → verify → log in → reset password using the real test inbox (ayaysaxena@gmail.com, or `ayaysaxena+<label>@gmail.com` for extra accounts).

## API security

- [x] **Protect `GET /api/leads`**: it currently returns every lead (names, emails, businesses) to anyone. Restrict it to internal admins, or remove it. *Done: only emails in ADMIN_EMAILS can list leads.*
- [x] Decide whether to keep `/docs` and `/openapi.json` public in production; turn them off if not needed. *Done: off in production (DOCS_ENABLED=false).*
- [ ] Every CRM endpoint must require `auth.current_user` and filter by the user's `business_id`, so one business can never read another's data.
- [x] Rate-limit the POS photo endpoint (`POST /api/pos/photo`) per business. Each photo is a paid Claude API call. *Done: POS and menu photos share a per-restaurant cap (AI_PHOTOS_PER_HOUR, AI_PHOTOS_PER_DAY).*
- [x] Put a request size limit (about 10 MB) in front of the API at the load balancer or Cloud Run level, as well as in the app. *Done: Caddy limits /api requests to 20 MB.*

## Production configuration

- [x] `COOKIE_SECURE=true` (the cookie is then only sent over HTTPS). *Done: set in deploy/env.template.*
- [x] New, randomly generated `JWT_SECRET` stored in Secret Manager. Never reuse the local one. *Done: generated on the server by init-env.sh (no Secret Manager on the Oracle pilot).*
- [ ] `ANTHROPIC_API_KEY` (for POS photo capture) stored in Secret Manager, with a monthly **spend limit** set in the Anthropic Console. Optionally set `POS_PHOTO_MODEL` to change the model (default `claude-opus-5-5`).
- [x] **Rename the session cookie from `cnx_session` to `__session`** (`SESSION_COOKIE` in `backend/auth.py`, plus the tests). Firebase Hosting removes every other cookie before forwarding requests to Cloud Run, so without this nobody stays logged in. *Done: not needed: the Oracle pilot doesn't use Firebase Hosting. Still needed if we move to Firebase.*
- [x] `REACT_APP_BACKEND_URL` set to the site's own URL, so `/api` calls go through the Firebase Hosting rewrite (same domain, no CORS needed). *Done: the production build calls /api on the same domain.*
- [x] `CORS_ORIGINS` limited to the real site URL (no `*`, no localhost), in case the Cloud Run URL is called directly. *Done: https://cinex360.com only.*

## Pilot hosting (Oracle Cloud Always Free, Singapore) — see DEPLOY.md

- [x] Docker images, production compose file, Caddy with automatic HTTPS, nightly backups, deploy script. *Done; the whole stack was run and tested locally on 27 October 2026, including a backup restore.*
- [ ] Oracle account (home region Singapore), Ampere server, Security List ports 80/443.
- [ ] GoDaddy DNS: `A @` → server IP, `CNAME www` → `cinex360.com`.
- [ ] Resend: domain verified (SPF/DKIM records in GoDaddy), API key in `backend/.env.production`.
- [ ] First deploy and the checks in DEPLOY.md step 6 (health, certificate, sign-up email, visitor IPs).
- [x] Encrypted off-site copies of the nightly backups (database + photos) to Object Storage. *Built and tested locally on 17 November 2026 (restic, `deploy/test-offsite-backup.sh`); 30 daily + 12 monthly copies.*
- [ ] Object Storage bucket `cinex360-backups` and a Customer Secret Key created, settings in `backend/.env.production`, first off-site copy checked (DEPLOY.md, "Off-site backups").
- [ ] **Save the backup encryption key (`OFFSITE_BACKUP_PASSWORD` from the server's `deploy/.env`) in a password manager.** Without it the off-site copies can't be decrypted, and a new server needs the same value.
- [x] Removed Emergent's analytics and session recording (PostHog) from the website. *Done: it would have recorded owners' screens, including customer data.*

## Hosting & database (Google Cloud, Singapore) — later, if we move off the Oracle pilot

- [ ] Google Cloud project with billing enabled. Check the free trial credit and set a **budget alert**.
- [ ] **Cloud SQL for PostgreSQL 17** in `asia-southeast1`. Start on `db-f1-micro`, and move to a dedicated-core instance once restaurants use it daily (it has no SLA and ~25 connections).
- [ ] Automated backups and point-in-time recovery enabled on Cloud SQL, and a restore tested at least once.
- [ ] **Backend**: Dockerfile, deployed to **Cloud Run** in `asia-southeast1`, connected to Cloud SQL through the built-in Cloud SQL connection (Unix socket), not a public IP.
- [ ] Keep the SQLAlchemy pool small (e.g. `pool_size=2`, `max_overflow=2`) and cap Cloud Run's maximum instances, so total connections stay under Cloud SQL's limit.
- [ ] **Frontend**: production build deployed to **Firebase Hosting**, with a rewrite sending `/api/**` to the Cloud Run service. Confirm `asia-southeast1` is supported for Cloud Run rewrites.
- [ ] Run `alembic upgrade head` against production as part of every deploy.
- [ ] Custom domain connected to Firebase Hosting (HTTPS certificate is automatic).
- [ ] Error monitoring (e.g. Sentry, or Google Cloud Error Reporting) on the backend and frontend, so failures are noticed before customers report them.

## Legal & compliance (Singapore)

- [ ] Privacy Policy and Terms updated for real accounts and customer data. The current pages describe a prototype that only stores lead-form details.
- [ ] Marketing consent recorded per customer (when, how, which channel) before any WhatsApp, SMS or email marketing (PDPA).
- [ ] Check numbers against the Do Not Call (DNC) Registry before sending SMS or calls, where required.
- [x] Retention for staged POS uploads (`pos_import_files`). They keep every raw row, including customer names and phone numbers. Delete them automatically after a set period (e.g. 90 days), and include them in PDPA deletion requests. *Done: deleted after 90 days by the data_retention job (STAGED_UPLOAD_DAYS). Erasing a customer now also blanks their cells in staged uploads.*
- [x] Handle PDPA access and deletion requests: export everything held about a customer, and erase a customer by first setting `visits.customer_id` to NULL (keeps revenue totals), then deleting the customer row (removes their consents and tags too). *Done: customer profile → Download data / Erase (backend/privacy.py). Erasure also clears message logs, WiFi sign-ins (incl. device MAC), feedback comments, staged POS upload cells and rate-limit records, and is recorded in the activity log without personal details.*
- [ ] PDPA limits to decide: an erased diner is re-created if a later POS import or sign-up brings their phone/email again (consider a do-not-recreate list); photos aren't linked to diners, so photo removal is by hand; backups keep erased data until they expire (14 days locally, up to 12 months in the encrypted off-site copies): say so in the privacy policy.

## Website content

- [ ] Remove the "Prototype · Demo data" labels from pages that now show real functionality.
- [ ] Align the site's messaging with the product direction ("works with your existing POS"). The site currently promotes POS, kitchen display, tables and inventory, which aren't being built yet.

## Messaging, capture and campaigns (added 27 October 2026)

- [ ] **WhatsApp Business Platform**: a Meta Business account, a WhatsApp Business number and approved message templates (welcome voucher, campaigns, monthly summary). Set `WHATSAPP_PROVIDER=meta`, `META_WA_TOKEN`, `META_WA_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN` and **`WHATSAPP_APP_SECRET`** (without the secret, the webhook accepts unsigned requests). Point the webhook at `/api/webhooks/whatsapp`.
- [ ] **SMS provider** (Twilio, or a Singapore provider with a registered sender ID): `SMS_PROVIDER=twilio`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM`. Needed for WiFi codes sent by SMS.
- [ ] Set `MESSAGE_COST_WHATSAPP` / `MESSAGE_COST_SMS` / `MESSAGE_COST_EMAIL` to the real per-message rates, so campaign return is right.
- [ ] **Do Not Call Registry check** before SMS marketing to Singapore numbers (not built). WhatsApp and email need consent only, which is recorded.
- [ ] **Inbound email for POS reports**: an inbound service (Postmark, Mailgun, SendGrid) for `INBOUND_EMAIL_DOMAIN`, posting to `/api/webhooks/inbound-email` with the `X-Inbound-Secret` header set to `INBOUND_EMAIL_SECRET`.
- [x] **Background jobs on Cloud Run**: set `JOBS_ENABLED=false` (instances sleep, so an in-process loop is unreliable), set a random `JOBS_TOKEN`, and add a Cloud Scheduler job calling `POST /api/internal/jobs/run` with the `X-Jobs-Token` header every 15 minutes. *Done: on the Oracle server they run in their own `jobs` container. Use the Cloud Scheduler route only on Cloud Run.*
- [x] **Client IP behind the load balancer**: public rate limits (sign-up, stamps, claims, feedback, WiFi) and login limits key on the client IP. Make sure `X-Forwarded-For` from Google's front end is used, and can't be spoofed by clients. *Done: Caddy passes the visitor's IP and ignores visitor-supplied X-Forwarded-For. Check on the server after the first deploy (DEPLOY.md, step 6).*
- [ ] Review the public rate limits (`PUBLIC_MAX_PER_IP_PER_HOUR`, 10 attempts per number per day) once real traffic is seen; a busy restaurant's shared WiFi may need a higher per-IP limit.
- [x] **Secrets stored in business settings**: WiFi controller passwords and Square access tokens are in the `businesses.settings` / `pos_sources.config` JSON. Encrypt them (Cloud KMS) or move them to Secret Manager before real restaurants use them. *Done: encrypted with SECRETS_KEY (backend/secretbox.py). Keep a copy of the key in a password manager.*
- [ ] Replace pasted Square tokens with Square OAuth.
- [ ] Keep a copy of `SECRETS_KEY` (server `deploy/.env`) in a password manager after the first deploy.
- [ ] After the first deploy, check the site in a browser with the console open: the new Content Security Policy must not block anything (fonts, QR codes, photos, camera scanning).
- [x] **Leave `ALLOW_PRIVATE_IMPORT_URLS` unset** in production: it lets POS file links reach private network addresses. *Done: not in deploy/env.template.*
- [ ] Unsubscribe links are signed with `JWT_SECRET`; changing that secret invalidates links in emails already sent.
- [ ] Privacy Policy: describe WiFi sign-in data, feedback, stamp cards and campaign measurement (including the randomly held-back control group).
- [ ] Printed QR materials: have a designer turn the A6 cards into on-brand table cards and stands; check them at print size.

## AI, credits and photos (added 1 November 2026)

- [ ] **Anthropic API key** (`ANTHROPIC_API_KEY`) with a monthly spend limit in the Anthropic Console. Without it, drafts use templates.
- [ ] **Image service key** (`OPENAI_API_KEY`, model in `IMAGE_MODEL`) with a monthly spend limit. Compare cost per image against the credit prices in `backend/credits.py` before launch.
- [ ] Decide the monthly credit allowance per plan (`CREDITS_MONTHLY_ALLOWANCE`, 20 for the pilot) and set `ADMIN_EMAILS` so Cinex360 staff can add credits.
- [ ] **Photos are personal data too** (diners may appear in them): include the photo library in PDPA deletion requests; off-server copies of `deploy/backups/cinex360-media-*.tar.gz` along with the database dumps. The encrypted off-site copies keep the photo library and database for up to 12 months: say so in the privacy policy's retention section (erased diners disappear from backups as old copies expire).
- [ ] Meta's AI label: when Instagram publishing is connected, mark AI-generated and AI-enhanced images as AI when posting, where Meta requires it.
- [ ] Review the guardrail defaults (20% / S$10 max discount, 300 campaign messages a week) with the first restaurants.
