# Deploying Cinex360

Cinex360 runs on one Linux server with Docker: PostgreSQL, the API, a background job runner, Caddy (HTTPS and the
website) and nightly backups. The pilot uses **Oracle Cloud's Always Free** server in Singapore. Nothing in the setup
is specific to Oracle, so it moves to any other cloud by copying the database (see [Moving to another server](#moving-to-another-server)).

Files: [deploy/](deploy/) (compose file, Caddy config, scripts, settings template), `backend/Dockerfile`, `frontend/Dockerfile`.

## What runs where

| Service | What it does |
|---|---|
| `web` | Caddy: HTTPS certificates (automatic), the React website, `/api/*` passed to the API. Ports 80 and 443 |
| `api` | FastAPI, 2 workers. Not reachable from the internet except through Caddy |
| `jobs` | Automatic campaigns, monthly reports, POS imports, stock reminders, data clean-up, every 15 minutes |
| `migrate` | Runs `alembic upgrade head` on every deploy, then exits |
| `db` | PostgreSQL 17, data in a Docker volume |
| `backup` | Database dump every night at 3am Singapore time into `/opt/cinex360/deploy/backups`, kept 14 days |

## First deployment

### 1. Create the server (Oracle Cloud)
1. Sign up at cloud.oracle.com. Choose **Singapore** as the home region; it can't be changed later.
2. Create a compute instance:
   - Image **Ubuntu 24.04**; shape **VM.Standard.A1.Flex** (Ampere), 2 OCPUs, 12 GB memory; boot volume 100 GB.
   - SSH key: **Paste public key**, the contents of `~/.ssh/cinex360_deploy.pub` on the deploying PC.
   - A public IPv4 address.
   - "Out of capacity": try another availability domain, or again later.
3. Open the web ports: Networking → Virtual cloud networks → your network → Security Lists → Default →
   add ingress rules for **TCP 80** and **TCP 443** (and UDP 443) from `0.0.0.0/0`.
   (The server's own firewall is opened by `server-setup.sh`.)
4. Optional but recommended: upgrade the account to **Pay As You Go**. Free-tier usage stays free, and Oracle won't
   reclaim the server if it's idle.

### 2. Point the domain at the server (GoDaddy → DNS)
- Delete both `A` records for `@` (GoDaddy's parked page) and add **`A @ → <server IP>`**.
- **`CNAME www → cinex360.com`**.
- Check with `nslookup cinex360.com` until it shows the server IP (usually minutes, up to a few hours).

Caddy requests the HTTPS certificate as soon as the domain points at the server, so do this before step 5.

### 3. Email sending (Resend)
1. Sign up at resend.com → Domains → add `cinex360.com`.
2. Add the DNS records Resend shows (SPF/DKIM `TXT` records, and an `MX` record on the `send` subdomain) in GoDaddy.
   They don't affect any other email. Wait until Resend shows the domain as verified.
3. API Keys → create a key with "Sending access".

### 4. Secrets file on your PC
Create `backend/.env.production` (Git ignores it; never paste these into chat):
```
RESEND_API_KEY=re_...
ADMIN_EMAILS=ayaysaxena@gmail.com
ANTHROPIC_API_KEY=sk-ant-...      # optional: photos of POS reports and menus
SQUARE_APP_ID=sq0idp-...          # optional: "Connect with Square" (developer.squareup.com → your app)
SQUARE_APP_SECRET=sq0csp-...
```
For Square, set the app's OAuth redirect URL (Square Developer Console → OAuth → Production) to
`https://cinex360.com/api/pos/square/callback`.
The deploy uploads it, merges it into the server's settings and deletes the uploaded copy. The database password,
session secret and other internal secrets are generated on the server.

### 5. Deploy (Git Bash, from the repo root)
```bash
deploy/deploy.sh <server-ip> --setup
```
`--setup` installs Docker, opens the firewall, adds swap and automatic security updates (first time only). The first
build takes 10–15 minutes on the free server. Later deploys: `deploy/deploy.sh <server-ip>`.

### 6. Check it
- `https://cinex360.com/api/health` shows `{"status":"ok"}`, and the padlock shows a valid certificate.
- Sign up with a real address (e.g. `ayaysaxena+pilot@gmail.com`), receive the confirmation email, open the link.
- **Visitor IPs:** on the server, `sudo docker compose -f /opt/cinex360/deploy/docker-compose.prod.yml logs api | tail`
  should show public IP addresses, not `172.x.x.x`. If every request shows the same `172.` address, the rate limits would
  be shared by all visitors: tell Claude, and switch the `web` service to host networking.
- `https://www.cinex360.com` redirects to `https://cinex360.com`.

## Everyday operations

Connect: `ssh -i ~/.ssh/cinex360_deploy ubuntu@<server-ip>`, then `cd /opt/cinex360/deploy`.

| Task | Command (on the server, in `/opt/cinex360/deploy`) |
|---|---|
| Status | `sudo docker compose -f docker-compose.prod.yml ps` |
| Logs | `sudo docker compose -f docker-compose.prod.yml logs -f --tail 100 api` (or `jobs`, `web`, `db`) |
| Restart the app | `sudo docker compose -f docker-compose.prod.yml restart api jobs` |
| Change a setting | edit `.env`, then `sudo docker compose -f docker-compose.prod.yml up -d` |
| Back up now | `sudo docker compose -f docker-compose.prod.yml exec backup sh /backup.sh now` |
| Database shell | `sudo docker compose -f docker-compose.prod.yml exec db psql -U cinex360` |

### Off-server copy of backups
Backups on the same server don't survive losing the server. Copy them regularly, e.g. weekly from your PC:
```bash
scp -i ~/.ssh/cinex360_deploy "ubuntu@<server-ip>:/opt/cinex360/deploy/backups/*.dump" ./cinex360-backups/
```
(Later: upload automatically to Oracle Object Storage, which has a free allowance.)

### Restore a backup
```bash
cd /opt/cinex360/deploy
sudo docker compose -f docker-compose.prod.yml stop api jobs
sudo docker compose -f docker-compose.prod.yml exec -T db dropdb -U cinex360 --force cinex360
sudo docker compose -f docker-compose.prod.yml exec -T db createdb -U cinex360 cinex360
sudo docker compose -f docker-compose.prod.yml exec -T db pg_restore -U cinex360 -d cinex360 < backups/cinex360-YYYYMMDD-HHMM.dump
sudo docker compose -f docker-compose.prod.yml start api jobs
```
A restore was tested on 27 October 2026 (dump → fresh database → same row counts and schema version).

### Rolling back a bad deploy
Redeploy the previous version of the code (`git checkout <previous commit>`, then `deploy/deploy.sh <server-ip>`).
Database migrations only move forward; if a migration itself is the problem, restore the backup taken before the deploy
(run "Back up now" before risky deploys).

## Moving to another server

1. Deploy to the new server (steps 1, 5) but don't change DNS yet.
2. On the old server: stop `api` and `jobs`, run "Back up now", copy the newest dump to the new server.
3. On the new server: restore it (above), and copy the old server's `deploy/.env` across (same `JWT_SECRET` keeps
   everyone signed in and unsubscribe links working).
4. Point the domain's `A` record at the new server. Printed QR codes keep working because they use the domain.

## Building on a PC with Avast (or other HTTPS-scanning antivirus)
The server doesn't need this. To build the images locally, pass the antivirus certificate as a build secret:
```bash
docker build --secret id=extra_ca,src="C:/ProgramData/Avast Software/Avast/wscert.pem" -t cinex360-api backend
docker build --secret id=extra_ca,src="C:/ProgramData/Avast Software/Avast/wscert.pem" -t cinex360-web frontend
```
To run the production stack locally for testing, use a settings file with `SITE_DOMAIN=http://localhost`,
`COOKIE_SECURE=false` and Mailpit for email (`SMTP_HOST=host.docker.internal`, `SMTP_PORT=1025`, `SMTP_TLS=false`):
```bash
cd deploy
ENV_FILE=/path/test.env docker compose -p cinex360-localtest --env-file /path/test.env -f docker-compose.prod.yml up -d
```
