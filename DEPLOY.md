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
```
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

### Off-site backups (encrypted, Oracle Object Storage)
Backups on the same server don't survive losing the server. After each nightly backup (and the one before each
deploy) the `backup` service sends the new database dump and the photo library to an Object Storage bucket,
**encrypted on the server before upload**. Diners' personal data is in there (PDPA), so the bucket only ever holds
ciphertext, with no readable file names.

**Tool: [restic](https://restic.net) 0.19.1** (pinned in `deploy/backup.Dockerfile`, multi-arch image incl. ARM).
Chosen over rclone-crypt or age + rclone because it does all of it in one tested tool: client-side encryption
(AES-256 with a key derived from `OFFSITE_BACKUP_PASSWORD`), any S3-compatible store (not tied to Oracle),
built-in retention (`forget --keep-daily/--keep-monthly`), integrity checks (`restic check`) and deduplication.
Deduplication matters for the free allowance: the photo library is sent as a folder, so each night only new
photos are uploaded, instead of a fresh full archive every night.

**Retention:** the last 30 daily copies plus one per month for 12 months (`OFFSITE_KEEP_DAILY`,
`OFFSITE_KEEP_MONTHLY`); until those slots are full restic also keeps the very first copy. Local copies in `deploy/backups/` stay at `BACKUP_KEEP_DAYS` (14).

**Size:** Oracle Always Free includes **20 GiB of Object Storage** per account (Standard + Infrequent + Archive
combined). Check the bucket's size in the console now and then (Bucket details → "Approximate size").

**Setup (once, in the Oracle console, home region Singapore):**
1. Storage → Object Storage → Buckets → **Create bucket**: name `cinex360-backups`, Standard tier, keep
   "Encrypt using Oracle managed keys". Leave visibility **Private**.
2. Note the **Namespace** (Tenancy details, or the bucket's details page).
3. Profile (top right) → My profile → **Customer secret keys** → Generate secret key, name `cinex360-backup`.
   Copy the secret now (it's shown once); the **Access key** is shown in the list afterwards.
   (Better: create a separate user in a group whose policy only allows
   `manage objects in compartment <compartment> where target.bucket.name='cinex360-backups'`, and make the key for that user.)
4. Add to `backend/.env.production` on your PC (deploy.sh uploads them into the server's `deploy/.env`):
   ```
   OFFSITE_S3_ENDPOINT=https://<namespace>.compat.objectstorage.ap-singapore-1.oraclecloud.com
   OFFSITE_S3_REGION=ap-singapore-1
   OFFSITE_S3_BUCKET=cinex360-backups
   OFFSITE_S3_ACCESS_KEY_ID=<access key>
   OFFSITE_S3_SECRET_ACCESS_KEY=<secret key>
   ```
5. Deploy, then run "Back up now" and check the end of the output says `Off-site copy done`.
6. **Save `OFFSITE_BACKUP_PASSWORD` in the password manager** (`grep OFFSITE_BACKUP_PASSWORD deploy/.env` on the
   server; init-env.sh generates it). Without it the off-site copies can't be decrypted by anyone, including us.
   On a new server, put the same value in `backend/.env.production` before the first deploy (or copy the old `.env`).

While the storage settings are blank, each run logs `Off-site copy skipped` and the local backups carry on.
A failed upload logs `OFF-SITE BACKUP FAILED: ...` (`logs backup`), makes "Back up now" exit with code 2, and
doesn't stop the next night's run; a deploy goes ahead with a warning when only the off-site copy failed.

| Task | Command (on the server, in `/opt/cinex360/deploy`) |
|---|---|
| Last night's result | `sudo docker compose -f docker-compose.prod.yml logs backup --since 24h` |
| List off-site copies | `./restore-offsite.sh list` |
| Check the copies are intact | `sudo docker compose -f docker-compose.prod.yml exec backup sh /backup.sh check` (monthly: add `--read-data-subset=10%`) |

The whole flow (skip, upload, ciphertext only, wrong password, retention, restore) is tested by
`deploy/test-offsite-backup.sh`, which runs locally with Docker and a throwaway S3 store.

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

### Restore from an off-site copy
When the server's own backups are gone (new server, deleted files). The `db` and `backup` services must be running
with the **same** `OFFSITE_*` settings and `OFFSITE_BACKUP_PASSWORD` as before.
```bash
cd /opt/cinex360/deploy
./restore-offsite.sh list            # copies with their ID and time
./restore-offsite.sh latest          # or: ./restore-offsite.sh <ID>
```
It downloads and decrypts into `deploy/backups/offsite-restore/`, asks before replacing anything, stops `api` and
`jobs`, replaces the database, copies the photos back into the photo library, and starts `api` and `jobs` again.
To only download and decrypt a copy (e.g. to look at it), run
`sudo docker compose -f docker-compose.prod.yml exec backup sh /backup.sh fetch <ID>`, or answer "no" to the question.
Delete `deploy/backups/offsite-restore/` afterwards: it holds decrypted personal data.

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
