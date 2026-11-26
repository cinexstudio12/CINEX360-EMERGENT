# Cinex360 handoff (14 November 2026)

Where things stand, what was decided, and what happens next. Read this first in any new session (Claude Code,
Cowork, or a person). Details live in the linked files:

- [MVP_PLAN.md](MVP_PLAN.md): features F1–F21, issues and status
- [DEPLOY.md](DEPLOY.md): deployment and day-to-day operations
- [GO_LIVE.md](GO_LIVE.md): launch checklist
- [TODO.md](TODO.md), [ROADMAP.md](ROADMAP.md)

---

## 1. Status

- **Built and tested locally:** everything in MVP_PLAN.md Phases 1–2:
  - Today and the Growth Score
  - onboarding interview
  - calendar
  - content drafts and photo library (AI images charged in credits)
  - review replies
  - Advisor / Co-pilot modes, guardrails and activity log
  - notifications
  - credits
  - plus everything built earlier: capture, campaigns, results, WiFi, POS imports, inventory.
- **Tests:** 221 backend, 29 frontend, 7 browser walkthroughs, all passing.
- **Production setup is ready but not deployed:** Docker, Caddy (HTTPS), nightly backups of the database and photos, and a deploy script in `deploy/`.
- **Committed, not pushed:** the work is in commit `83e0ab1` on branch `local-crm-pos` (local only). The repo is `github.com/cinexstudio12/CINEX360-EMERGENT` (private).
- **Done 14 November (second session), not yet committed:**
  - **Credential encryption:** Square tokens and WiFi controller passwords are encrypted with `SECRETS_KEY` (`backend/secretbox.py`); production won't start without it. `init-env.sh` generates it. `scripts/encrypt_secrets.py` encrypts older plain values and re-encrypts after a key change.
  - **Leak fixed:** `GET /api/capture/settings` was returning the whole business settings, including the WiFi controller password. It now returns only the capture settings.
  - **CI/CD:** `.github/workflows/ci.yml` (tests, build, pip-audit, yarn audit, gitleaks, Bandit, Semgrep, Trivy), `deploy.yml` (manual deploy), `dependabot.yml`. Deploys now go through `deploy/release.sh`: backup, then build, then health check, with automatic rollback to the previous images.
  - **Vulnerable libraries updated:** pillow 13, certifi, dnspython, opentelemetry-api, axios 1.21.1, zod 4.6.7, plus pinned build-tool sub-dependencies. pip-audit and yarn audit (high/critical) are clean.
  - **Hardening:** Content Security Policy and COOP headers in Caddy; key-only SSH and fail2ban in `server-setup.sh`. POS and menu photo reads are capped per restaurant (`AI_PHOTOS_PER_HOUR`=10, `AI_PHOTOS_PER_DAY`=40).
- **Waiting on outside approvals:** Instagram (Meta App Review), Google Business Profile API, WhatsApp (Meta Tech Provider or a partner).

## 2. Decisions made

| Topic | Decision | Why |
|---|---|---|
| Hosting for the pilot | **Oracle Cloud Always Free**, one Ampere Ubuntu server running Docker | Free, a real Linux server, no lock-in (plain Docker and PostgreSQL) |
| Region | **India West (Mumbai)**: the account was created there by mistake, and the home region can't be changed | Fine for a pilot. Adds about 50–70 ms from Singapore. Move to Singapore later (about an hour, invisible to users) |
| Account owner | Oracle account under **your brother's Indian company**; verified with **his personal card** | See risks in section 6 |
| Domain | `cinex360.com` (GoDaddy) | Always use the domain, never the IP: printed QR codes contain it |
| Email sending | **Resend** (SMTP) from `noreply@cinex360.com` | Free tier, simple DNS setup |
| Code hosting and CI/CD | **GitHub + GitHub Actions** (not GitLab) | Code is already there; more free CI minutes; free Dependabot; no small-team user cap |
| Vercel | Not used | Free plan isn't for commercial use; 4.5 MB upload limit; no background jobs |
| Market | Singapore only for now | MOM public holidays 2026–27 are built in |
| Workspace screens | Today, Calendar, Content, Diners, Reviews, Results, Settings (+ POS data, Inventory, Integrations under "More tools") | From the F1–F19 list |
| AI images | Charged in **credits** (enhance 1, generate 3; 20 free a month). Enhancing must not change the food; generated images are labelled as AI | |

## 3. What's needed from you to go live

| # | Who | Task | Why |
|---|---|---|---|
| 1 | Brother | Add **you and your co-founder as Oracle administrators**; **everyone turns on MFA** | Nobody depends on one login |
| 2 | You | **Create the server** (steps in section 4) and send Claude the **public IP** | Where the app runs |
| 3 | You | **Open ports 80 and 443** in the Security List | Website and HTTPS |
| 4 | You / brother | **US$1 budget alert** | Protects your brother's card |
| 5 | You | **GoDaddy DNS:** `A @ → server IP`, `CNAME www → cinex360.com` | The domain points to the server |
| 6 | You | **Resend:** add the domain, add its DNS records in GoDaddy, create an API key | Sign-up, verification and password emails |
| 7 | You | Create **`backend/.env.production`** on your PC with `RESEND_API_KEY=…`, `ADMIN_EMAILS=…` and, optionally, `ANTHROPIC_API_KEY=…` / `OPENAI_API_KEY=…` (set spend limits on their websites). **Never paste keys into chat** | Secrets reach the server without passing through chat |
| 8 | You | Say **yes to committing and pushing** the current work (to a branch, merged into `main`) | CI/CD runs from GitHub |
| 9 | You | Later: add **two GitHub secrets** (server address and a deploy key Claude generates) | GitHub can deploy to the server |
| 10 | You | Start the **Meta and Google applications** (MVP_PLAN.md, Phase 0) | They take weeks |

When the IP arrives, Claude runs `deploy/deploy.sh <ip> --setup` and the checks in DEPLOY.md step 6
(health, HTTPS, sign-up email, visitor IPs).

## 4. Creating the Oracle server (step by step)

Sign in at **cloud.oracle.com** (only enter details on `oracle.com` / `oraclecloud.com` sites). The region at the top
right should be **India West (Mumbai)**.

1. **☰ → Compute → Instances → Create instance.** Name: `cinex360-prod`. Compartment: default (root).
2. **Image and shape → Edit:**
   - **Change shape → Ampere → VM.Standard.A1.Flex**, **2 OCPUs, 12 GB memory** (shows *Always Free-eligible*).
   - **Change image → Ubuntu → Canonical Ubuntu 24.04** (not "Minimal").
3. **Networking:** create a new virtual cloud network and public subnet; **Automatically assign public IPv4 address: on**.
4. **Add SSH keys → Paste public keys:**
   ```
   ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAILlf6to/SbTyzC6KApK4mhDZZkQcNIP11vwNZ++9frho cinex360-deploy
   ```
   (The private half is at `~/.ssh/cinex360_deploy` on Ayushi's PC. Never share that file.)
5. **Boot volume:** tick *Specify a custom boot volume size* → **100 GB**. Leave encryption as it is.
6. **Create**, wait for **Running**, then copy the **Public IP address**.

**"Out of capacity" error:** retry later or at night, or start with 1 OCPU / 6 GB (it can be resized later). Upgrading to
pay-as-you-go usually helps, and Always Free usage stays free.

**Open the ports:** instance page → subnet link → **Security Lists → Default Security List → Add Ingress Rules**:
- source `0.0.0.0/0`, TCP, destination port **80**;
- source `0.0.0.0/0`, TCP, destination port **443**.

Leave the SSH rule (22) in place.

**Keep the IP from changing (optional):** the normal public IP survives restarts; it only changes if the server is
deleted. To reserve it: **Attached VNICs → VNIC → IPv4 Addresses → Edit**, set *No public IP* and save, then edit again
and choose *Reserved public IP → Create new*. Skip this if Oracle asks for payment or says you've hit a limit.

**Also in the console:**
- **Billing & Cost Management → Budgets → Create budget**: US$1, alert at 100%, to your brother's email.
- **Identity & Security → Domains → Default → Users**: create users for you and your co-founder and add them to **Administrators**.

## 5. MFA (multi-factor authentication)

MFA means signing in needs your password **plus** a second proof from your phone, so a stolen password isn't enough.

| Option | How | Use? |
|---|---|---|
| Push notification | Tap "Approve" on your phone (Oracle: **Oracle Mobile Authenticator** app) | ✅ Easiest |
| Authenticator app code | A 6-digit code from Google or Microsoft Authenticator, 1Password… | ✅ Very good |
| Passkey / security key | Fingerprint, Face ID or a USB key | ✅ Strongest |
| SMS code | A text message | ⚠️ Vulnerable to SIM-swap scams; avoid if there's another option |

- **Never approve a sign-in you didn't start.** Deny it and change your password.
- **Save the backup codes** in a password manager or on paper.
- **Turn it on for:** Oracle (everyone), GitHub, **GoDaddy** (whoever controls the domain controls the site), Resend,
  Meta, Google, Anthropic, OpenAI, and the **Gmail accounts** behind them all.

## 6. Data location, PDPA and account ownership

- **India hosting is allowed for Singapore data** under the PDPA, with safeguards:
  - **The restaurant's role:** each restaurant controls its diners' data, and must make sure it's protected to a
    standard comparable to the PDPA when it goes overseas, usually by contract.
  - **The contract:** this needs a short **data processing agreement (DPA)** between the restaurant and whichever
    company provides Cinex360. If Ayushi's agency is the provider and the Indian company hosts, a second DPA between
    those two companies. The DPA says:
    - the data is used only for the restaurant's marketing;
    - it's kept secure;
    - it's deleted on request or when the agreement ends;
    - breaches are reported.
  - **Tell people where the data is:** say in the **privacy policy** and the pilot agreement that data is hosted on Oracle Cloud in India.
  - **Keep evidence:** a copy of **Oracle's data processing terms**.
  - **Get it checked:** a lawyer should review the DPA before a paying client signs. India's DPDP Act may apply to the Indian company; check with an Indian lawyer.
- **Account ownership risks:**
  - The Oracle contract belongs to the brother's company, and the card is his personally.
  - Free tier: the card isn't charged.
  - **Before upgrading to pay-as-you-go**, switch to a company card (Billing → Payment Method), or agree in writing who pays.
  - Put in writing who owns the **code, the data and the domain**.
- **Later:** when a Singapore company exists, create an Oracle account in its name with **Singapore as home region**
  and move the app (DEPLOY.md, "Moving to another server").

## 7. CI/CD (GitHub Actions)

Workflows live in `.github/workflows/`. They're free within GitHub's monthly minutes for private repos (one CI run is
about 8–10 minutes). Building happens on the Oracle server itself, which is native ARM and uses no GitHub minutes.

| Workflow | When | What |
|---|---|---|
| **CI** | Every push and pull request | Backend tests (throwaway PostgreSQL), frontend tests, production build, security scans: `pip-audit` and `yarn audit` (vulnerable libraries), **gitleaks** (leaked secrets), **Bandit / Semgrep** (risky code), **Trivy** (Docker images). Merging is blocked unless everything passes |
| **Deploy** | Manual "Deploy" button on `main` | Back up the database → server pulls the code (read-only deploy key) → rebuild → migrations → `/api/health` check → **automatic rollback** if it fails |
| **Dependabot** | Weekly | Pull requests for library security updates |

Optional **staging**: split the free allowance into two servers (`staging.cinex360.com` and production); changes go to
staging first.

**GitHub vs GitLab:** GitHub chosen. It has about 2,000 free CI minutes a month (GitLab about 400), free Dependabot,
no 5-user cap on free private groups, and nothing to move. GitHub's paid CodeQL is replaced by free scanners
(Semgrep, Bandit, gitleaks, Trivy). Switching later would take about a day.

## 8. Security

**Already in place:**
- HTTPS everywhere (automatic certificates, HSTS).
- Argon2 password hashes, login rate limits, email verification, sign out everywhere.
- Each restaurant's data separated, with tests proving it.
- Database not reachable from the internet; the app runs as a non-root user.
- Upload limits; GPS location stripped from photos.
- Nightly backups (restore tested); Emergent's tracking script removed.
- Encrypted off-site backups built: after each nightly backup, restic encrypts the database dump and photo library on the server and uploads them to an S3-compatible bucket (Oracle Object Storage), keeping 30 daily + 12 monthly copies; `deploy/restore-offsite.sh` restores. Tested locally; switched on once the bucket and keys are in `deploy/.env` (DEPLOY.md, "Off-site backups").
- Guardrails and an activity log for every action.

**To add before real clients:**
- **Server:** SSH by key only (no passwords), fail2ban, firewall limited to 22/80/443, automatic security updates (already on).
- **Website:** a Content Security Policy and other browser security headers in Caddy.
- **Turn on the off-site backups:** create the Oracle bucket and Customer Secret Key, fill the `OFFSITE_S3_*` settings, and save `OFFSITE_BACKUP_PASSWORD` in a password manager.
- **Monitoring:** UptimeRobot (downtime alerts), Sentry free tier (errors).
- **Before launch:** an OWASP ZAP scan against staging, and the GO_LIVE.md review.

## 9. Where credentials are stored

| What | Where | Protection |
|---|---|---|
| Owners' and staff passwords | Database | **One-way argon2 hash**; nobody can read them |
| Login sessions | Browser cookie | Can't be read by page scripts, HTTPS only, can be revoked |
| **Restaurants' connected accounts** (Square token, WiFi controller password; later Instagram, Google, WhatsApp) | Database | Never shown back in the app. **Encrypted** with `SECRETS_KEY`, which is kept only in the server's `deploy/.env` (later Oracle Vault) |
| Platform keys (Anthropic, OpenAI, Resend, Meta) | Server settings file `deploy/.env`, readable only by the server user | Never in Git or chat. GitHub only holds the deploy key and server address |
| Diners' data | PostgreSQL on the server | Not reachable from the internet; Oracle encrypts disks at rest; backups encrypted before leaving the server |
| Instagram, Google and Square connections | Database (encrypted) | Use their official **"Connect" (OAuth)** buttons, so restaurants never give us passwords. We keep only access tokens they can revoke |

**Keep a copy of the encryption key in a password manager** (Bitwarden, 1Password). If it's lost, restaurants
would have to reconnect their accounts.

## 10. Who does what with Claude

- **Claude Code (this VS Code session, on Ayushi's PC):** code, CI/CD workflows, commits (with permission), SSH and
  deploys to the server, security hardening, credential encryption, document drafts (privacy policy, DPA).
- **Claude with computer use / Cowork (desktop app), or by hand:** clicking through the Oracle, GoDaddy, Resend and GitHub
  settings pages, while you watch and approve.
- **Always done by a person, never by Claude:** signing in and approving MFA; entering or changing card or payment
  details; creating and copying API keys or passwords (paste them into `backend/.env.production` yourself); accepting
  terms; anything involving money.

**Picking this up again:**
- In **VS Code**, open the Claude Code panel's session history.
- In a **terminal**, run `claude --resume` in the project folder.
- The raw history is in `C:\Users\ayush\.claude\projects\c--projects-CINEX360-EMERGENT\`.
- This Claude Code session doesn't appear on claude.ai or in Cowork; share this file instead.

## 11. Next steps, in order

1. Create the Oracle server, open the ports, add the budget alert, admins and MFA (sections 4–5). Send the IP.
2. Resend account, DNS records, `backend/.env.production` (section 3, items 5–7).
3. Approve committing and pushing. CI/CD, credential encryption and security hardening are built (see Status). After pushing: protect `main` so the CI checks must pass, then add the `DEPLOY_HOST` / `DEPLOY_SSH_KEY` secrets (see `.github/workflows/deploy.yml`). **Save `SECRETS_KEY` from the server's `deploy/.env` in a password manager** after the first deploy.
4. First deployment and checks (DEPLOY.md, step 6).
5. Pilot agreement with DPA and updated privacy policy (section 6). Claude can draft both; a lawyer should check them.
6. Start the Meta and Google applications (MVP_PLAN.md, Phase 0).
