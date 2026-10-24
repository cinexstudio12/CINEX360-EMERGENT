# Go-live checklist

Everything here must be done before Cinex360 is reachable on the internet by real users.
Tick items off as they are completed and add new ones as they come up.

## Accounts & login

- [ ] **Email-sending service**: set up Resend, Postmark or AWS SES (`ap-southeast-1`). Send from our own domain (e.g. `noreply@cinex360.com`) with SPF and DKIM records configured, so mail doesn't land in spam. Email verification and password reset both depend on this.
- [ ] **Email verification**: new accounts confirm their email before they can use the workspace. This stops sign-ups made with someone else's address.
- [ ] **Forgot password**: email a single-use reset link that expires after a short time.
- [ ] **Login rate limiting**: limit repeated failed logins per email and per IP address, to slow down password guessing.
- [ ] **Session revocation**: be able to sign out a user everywhere, e.g. when a staff member leaves. Build this together with staff accounts and invites. Until then, a session token stays valid for up to `SESSION_DAYS`, even after logout.
- [ ] Manual end-to-end test of sign-up → verify → log in → reset password using the real test inbox (ayaysaxena@gmail.com, or `ayaysaxena+<label>@gmail.com` for extra accounts).

## API security

- [ ] **Protect `GET /api/leads`**: it currently returns every lead (names, emails, businesses) to anyone. Restrict it to internal admins, or remove it.
- [ ] Decide whether to keep `/docs` and `/openapi.json` public in production; turn them off if not needed.
- [ ] Every CRM endpoint must require `auth.current_user` and filter by the user's `business_id`, so one business can never read another's data.
- [ ] Rate-limit the POS photo endpoint (`POST /api/pos/photo`) per business. Each photo is a paid Claude API call.
- [ ] Put a request size limit (about 10 MB) in front of the API at the load balancer or Cloud Run level, as well as in the app.

## Production configuration

- [ ] `COOKIE_SECURE=true` (the cookie is then only sent over HTTPS).
- [ ] New, randomly generated `JWT_SECRET` stored in Secret Manager. Never reuse the local one.
- [ ] `ANTHROPIC_API_KEY` (for POS photo capture) stored in Secret Manager, with a monthly **spend limit** set in the Anthropic Console. Optionally set `POS_PHOTO_MODEL` to change the model (default `claude-opus-5-5`).
- [ ] **Rename the session cookie from `cnx_session` to `__session`** (`SESSION_COOKIE` in `backend/auth.py`, plus the tests). Firebase Hosting removes every other cookie before forwarding requests to Cloud Run, so without this nobody stays logged in.
- [ ] `REACT_APP_BACKEND_URL` set to the site's own URL, so `/api` calls go through the Firebase Hosting rewrite (same domain, no CORS needed).
- [ ] `CORS_ORIGINS` limited to the real site URL (no `*`, no localhost), in case the Cloud Run URL is called directly.

## Hosting & database (Google Cloud, Singapore)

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
- [ ] Retention for staged POS uploads (`pos_import_files`). They keep every raw row, including customer names and phone numbers. Delete them automatically after a set period (e.g. 90 days), and include them in PDPA deletion requests.
- [ ] Handle PDPA access and deletion requests: export everything held about a customer, and erase a customer by first setting `visits.customer_id` to NULL (keeps revenue totals), then deleting the customer row (removes their consents and tags too).

## Website content

- [ ] Remove the "Prototype · Demo data" labels from pages that now show real functionality.
- [ ] Align the site's messaging with the product direction ("works with your existing POS"). The site currently promotes POS, kitchen display, tables and inventory, which aren't being built yet.
