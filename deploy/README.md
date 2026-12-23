# Deploy guide (production VPS)

How to put the platform on our server (today a Hostinger VPS, https://twins.kjsindia.com), update it, roll back, and back it up.

Every command runs on the server (Linux), from the `deploy/` folder, unless it says otherwise.



## 1. What is in this folder

1. `docker-compose.prod.yml`: the whole system: database, API, website, nginx, Cloudflare Tunnel.

2. `.env.production.example`: every setting production needs. Copy it to `.env` and fill it in.

3. `nginx/default.conf`: nginx settings (sends `/api` to FastAPI, everything else to Next.js).

4. `deploy.sh`: update to the latest code (backup first, then migrate, then restart).

5. `backup.sh`: backup of the database and uploaded files.

6. `restore.sh`: put a backup back.

7. `db/`: the app's own limited database user (`init-app-user.sh`, runs once) and its rights (`grants.sql`).

8. `nginx/security-headers.conf`: security headers and the Content-Security-Policy, used by every page.

9. `host-nginx/`: a copy of the VPS's own nginx settings (the HTTPS one, outside Docker). Nothing installs it.


How a visitor reaches us:

   Internet -> Cloudflare (HTTPS) -> cloudflared (tunnel) -> nginx -> website / API -> database

No port on the server is open to the internet. cloudflared connects out to Cloudflare.

**The live Hostinger VPS is set up differently (since 23 Nov, backlog R118):**

   Internet -> host nginx on the VPS (HTTPS, ports 80 and 443) -> Docker nginx (127.0.0.1:8080) -> website / API

   i.    No Cloudflare and no cloudflared. The host nginx (installed on the VPS itself, not in Docker,
         version 1.26.3) holds the HTTPS certificate and sends http to https.
   ii.   The security headers and CSP come from the Docker nginx (`nginx/security-headers.conf`) and pass
         through the host nginx unchanged. Change them here, never on the server, or the next deploy undoes it.
   iii.  The host nginx config is copied in `host-nginx/` (30 Nov): `nginx.conf` is `/etc/nginx/nginx.conf`,
         `conf.d/kjs.conf` is `/etc/nginx/conf.d/kjs.conf`. `deploy.sh` does not install it: after a change on
         the server, copy it back here (no secrets; certificate paths are fine). It must have:
         - `server_tokens off;` in its `http { }` block (hides the version, ZAP SEC-04);
         - `proxy_set_header X-Forwarded-For $remote_addr;` (the visitor's real IP; without it every visitor
           shares one rate limit). Visitors connect to this nginx directly, so `$remote_addr` is the visitor,
           and it replaces any `X-Forwarded-For` they sent themselves;
         - `proxy_set_header X-Forwarded-Proto $scheme;`.
         After a change: `nginx -t && systemctl reload nginx` (a typo then never takes the site down).
         Check: `curl -sI https://twins.kjsindia.com | grep -i server` and
         `curl -s https://twins.kjsindia.com/x.php | grep -i nginx` both show no version number.
   iv.   `CF-Connecting-IP` is removed by the Docker nginx (no Cloudflare in front, so a visitor could fake it).
         Keep that line, also with Cloudflare: the visitor's IP reaches the API in `X-Forwarded-For`.
   v.    If Cloudflare is ever put in front of the host nginx again, change the host nginx first. Otherwise
         `$remote_addr` is Cloudflare's IP: visitors share login rate limits and audit rows record Cloudflare IPs.
         - Add `/etc/nginx/conf.d/cloudflare.conf` with one `set_real_ip_from <range>;` line for every range in
           https://www.cloudflare.com/ips/ (IPv4 and IPv6), then `real_ip_header CF-Connecting-IP;`.
           `$remote_addr` is then the visitor again, so the `X-Forwarded-For` line in iii stays as it is.
         - Only Cloudflare's ranges, never `0.0.0.0/0`: anyone else could fake their IP. Cloudflare changes
           the list sometimes, so check it again later.
         - `nginx -t && systemctl reload nginx`, then copy the file to `host-nginx/conf.d/`.
         - Check: open the site from a phone on mobile data. `tail /var/log/nginx/access.log` on the server must
           show the phone's own IP, not one of Cloudflare's ranges.
         With cloudflared (the tunnel) instead, traffic skips the host nginx: nothing to change here.



## 2. First-time setup

1. Install on the server

   i.    Docker Engine + the compose plugin: https://docs.docker.com/engine/install/
   ii.   git
   iii.  Check: `docker compose version`


2. Get the code

   The repo (github.com/Kjs-v/kjs-global-site) is private, so the server reads it with its own
   read-only deploy key:

   ```bash
   ssh-keygen -t ed25519 -C "vps-deploy" -f ~/.ssh/kjs_m_deploy -N ""
   cat ~/.ssh/kjs_m_deploy.pub
   cat >> ~/.ssh/config <<'EOF'
   Host github-kjs_m
     HostName github.com
     User git
     IdentityFile ~/.ssh/kjs_m_deploy
     IdentitiesOnly yes
   EOF
   chmod 600 ~/.ssh/config
   ```

   i.    On GitHub: kjs-global-site → Settings → Deploy keys → Add deploy key. Paste the `.pub` line,
         leave "Allow write access" unticked (needs the Kjs-v account).
   ii.   Check: `ssh -T github-kjs_m` answers "Hi Kjs-v/kjs-global-site!".
   iii.  The names say `kjs_m` (the old repo) on purpose: our server already uses them.

   ```bash
   sudo mkdir -p /var/www /srv/kjs/backups
   git clone git@github-kjs_m:Kjs-v/kjs-global-site.git /var/www/kjs
   cd /var/www/kjs/deploy
   ```

   Our server: the code is in `/var/www/kjs` (every command below runs from `/var/www/kjs/deploy`), the
   backups are in `/srv/kjs/backups`. Not sure? `docker inspect` on the backend container shows the folder:
   `docker inspect $(docker ps -q --filter name=backend | head -1) --format '{{ index .Config.Labels "com.docker.compose.project.working_dir" }}'`


3. Website videos (they are not in git, too big)

   ```bash
   python3 ../scripts/fetch_kjs_assets.py ../frontend/public/images/kjs /tmp/site-text.md
   ```


4. Settings

   ```bash
   cp .env.production.example .env
   chmod 600 .env          # only you can read it
   openssl rand -hex 32    # use this for SECRET_KEY
   openssl rand -hex 24    # use this for POSTGRES_PASSWORD (and inside MIGRATION_DATABASE_URL)
   openssl rand -hex 24    # a DIFFERENT one for APP_DB_PASSWORD (and inside DATABASE_URL)
   nano .env
   ```

   Two database users: `kjs` owns the tables (migrations, backups) and `kjs_app` is what the app uses.
   `kjs_app` may only read and write rows, and can never change the audit log.

   The API refuses to start if something is still unsafe (default secret, `http://` address,
   localhost in ALLOWED_ORIGINS, example database password). The log says exactly which one.


5. First deploy

   ```bash
   ./deploy.sh
   docker compose -f docker-compose.prod.yml run --rm backend python -m app.seed   # categories + first admin
   ```

   Check it on the server: `curl http://127.0.0.1:8080/api/health/ready` should say `"ready"`.

   Then log in, change the admin password (Profile), and delete the `FIRST_ADMIN_*` lines from `.env`.


6. Cloudflare Tunnel (makes the site reachable from the internet, with HTTPS)

   i.    Cloudflare dashboard -> Zero Trust -> Networks -> Tunnels -> Create a tunnel -> "Cloudflared".
   ii.   Name it `kjs`. Copy the token (the long text after `--token`).
   iii.  Put it in `.env` as `CLOUDFLARE_TUNNEL_TOKEN=...`
   iv.   In the tunnel: Public Hostname -> add `www.kjsindia.com` (or the chosen subdomain),
         Service: `HTTP`, URL: `nginx:80`.
   v.    Start it:

   ```bash
   docker compose -f docker-compose.prod.yml --profile tunnel up -d
   ```

   vi.   In Cloudflare -> SSL/TLS: mode "Full", turn on "Always use HTTPS" and HSTS.
   vii.  Leave Cloudflare's "Rocket Loader" and other script-injecting features OFF: our
         Content-Security-Policy would block them (and they aren't needed).


7. Nightly backups (cron)

   ```bash
   crontab -e
   # add this line: every night at 02:30
   30 2 * * * /var/www/kjs/deploy/backup.sh >> /srv/kjs/backups/backup.log 2>&1
   ```

   Check it is there: `crontab -l | grep kjs/deploy/backup.sh`. (On 7 Dec it was missing: only `deploy.sh`
   made backups.)



## 3. Everyday tasks

1. Update to the latest code on `main`

   ```bash
   ./deploy.sh
   ```

   It backs up, migrates, restarts, and waits for the health check. It keeps the last 3 image versions
   and writes the live version into `.env` (`TAG=<commit>`), so every later command uses that version.


2. Change a setting (batch size, feature on/off)

   Edit `../config/*.ini` and save. It applies within a few seconds. No restart.


3. Change a secret in `.env`

   ```bash
   docker compose -f docker-compose.prod.yml up -d --no-build    # recreates containers with the new values
   ```

   With laptop monitoring set up (`docker network inspect kjs_mon` works), add its file, or the backend leaves
   the monitoring network: `docker compose -f docker-compose.prod.yml -f docker-compose.monitoring.yml up -d --no-build`

   The same for the KJS lead platform (`docker network inspect kjs_leads` works): add `-f docker-compose.leads.yml`,
   or the backend leaves that network and "Send to portal" waits until the next deploy.

   Always use `--no-build` with a plain `up`: it runs the version recorded in `TAG`, never untested code.


4. Look at logs

   ```bash
   docker compose -f docker-compose.prod.yml logs -f --tail 100 backend
   docker compose -f docker-compose.prod.yml logs backend | grep <request_id>   # one request
   ```


5. See what is running

   ```bash
   docker compose -f docker-compose.prod.yml ps
   ```



## 4. Roll back (a new version is broken)

1. See which versions exist: `docker image ls kjs-api`  (tags are git commits, newest first)

2. Put the previous one in `.env` and start it:

   ```bash
   sed -i 's/^TAG=.*/TAG=<previous-commit>/' .env
   # with laptop monitoring: add  -f docker-compose.monitoring.yml  after docker-compose.prod.yml
   # with the lead platform: add  -f docker-compose.leads.yml  too
   docker compose -f docker-compose.prod.yml up -d --no-build backend frontend
   docker compose -f docker-compose.prod.yml exec -T nginx nginx -s reload   # find the new containers now
   ```

   Because the version is in `.env`, it stays rolled back after any restart.

3. If the broken version changed the database (a new migration), also restore the backup that
   `deploy.sh` made just before it (section 5).
   Going back to before breaks (migrations 0039, 0040)? Don't restore: follow the steps at the top of
   `backend/app/rollback_breaks.py` first, then only steps 1 and 2 here.

4. Fix the bug on a branch, merge to `main`, run `./deploy.sh` again.



## 5. Backups and restore

1. Where: `/srv/kjs/backups/` (change with `BACKUP_DIR=...`). Kept 14 days (`KEEP_DAYS=...`).

   i.    `db-<date>.dump`: the whole database.
   ii.   `files-<date>.tgz`: uploaded files (when `STORAGE_DRIVER=local`).


2. Restore

   ```bash
   ./restore.sh /srv/kjs/backups/db-20261210-023000.dump /srv/kjs/backups/files-20261210-023000.tgz
   ```

   It asks you to type RESTORE, then:

   i.    reads both backups in full (a bad one stops here: nothing changed, the app never stopped),
   ii.   stops the app,
   iii.  backs up the CURRENT state (so a wrong restore can be undone, with nothing missing),
   iv.   unpacks the new files aside (if you gave a files backup), so the disk needs room for both the
         old and the new files during the restore,
   v.    replaces the database in one transaction (if this fails, the database stays as it was),
   vi.   swaps in the new files,
   vii.  updates the tables to the current code version and re-applies the app user's rights,
   viii. starts the app again (also when something failed) and checks that the API answers. If the
         script was stopped during step v, the app stays stopped, because the restore may still finish.

   If it fails after step v, or the app doesn't work afterwards, it prints the exact `./restore.sh` command
   that puts the safety backup back. That command is also added to `/srv/kjs/backups/restore-undo.txt`
   (in case the SSH session drops), one entry per restore, newest at the end. Safety backups are named
   `...-before-restore`. When the restore ends, its entry says so: running that command later also
   throws away everything saved since then. If nothing was changed, the entry says there is nothing to undo.
   If an earlier restore is still running inside the database, it refuses to start: wait, then run it again.
   Changes to `restore.sh` or `backup.sh`: run `./test-restore.sh` on your own machine, never on the server.


3. Restore drill (once a month, and before go-live)

   i.    Copy the newest backup to another machine with Docker.
   ii.   Clone the repo, make a `.env` for testing, `docker compose -f docker-compose.prod.yml up -d db backend`.
   iii.  `./restore.sh <files> --yes`, then log in and check that recent data is there.
   iv.   Write the date and the result in `docs/track.md`.


4. Off-site copy (R2 bucket `kjs-bkp-prod`)

   A backup on the same disk is lost with the disk, and uploads in R2 have no other copy. So every night
   `backup.sh` also sends an encrypted copy of the database backup to the R2 bucket `kjs-bkp-prod`, and
   copies new uploads there (`backend/app/backup_r2.py`). No new tool: our own R2 code and `openssl`.

   i.    Set up once: Cloudflare > R2 > Manage API tokens > a NEW token, "Object Read & Write", only for
         `kjs-bkp-prod` (not the app's token: then a leaked app key can't wipe the backups). Copy
         `.env.backup.example` to `.env.backup`, fill it in, `chmod 600 .env.backup`. Keep `BACKUP_PASSPHRASE`
         in a password manager too: without it the off-site copies can't be opened.
   ii.   What is kept there: `db/<day>/db-....dump.enc` (one per night), `files/<key>` (every upload),
         `deleted/<day>/<key>` (an upload that disappeared from the app bucket, e.g. an approved delete or a
         mistake). Database backups and deleted uploads stay 30 days (`OFFSITE_KEEP_DAYS`), then go for good.
   iii.  Without `.env.backup`, `backup.sh` still makes the local backup and prints a WARNING every night.
   iv.   Check it: `docker compose -f docker-compose.prod.yml run --rm -T --no-deps -e R2_BACKUP_BUCKET
         -e R2_BACKUP_ACCESS_KEY_ID -e R2_BACKUP_SECRET_ACCESS_KEY backend python -m app.backup_r2 list`
         (after `set -a; . ./.env.backup; set +a`).
   v.    Get a database backup back (the server is gone, or the local backups are):
         `... python -m app.backup_r2 get db/<day>/<name>.enc > <name>.enc`, then
         `openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -pass env:BACKUP_PASSPHRASE < <name>.enc > <name>`,
         then `./restore.sh <name> --yes` (item 2 above).
   vi.   Put one lost upload back: `... python -m app.backup_r2 restore-file <key>` (the key is in the
         `files` table). After restoring an older database, uploads it points to that were deleted since are
         in `deleted/`: put them back the same way.
   vii.  Do the restore drill (item 3 above) with an off-site copy at least once before go-live.

5. Backups are readable only by the user who runs `backup.sh` (folder 700, files 600).
   Run the cron job as that same user, never as a shared account.


6. Being told when a backup fails or doesn't run (R11.i, R50.iv), and when the site is down (R45)

   i.    Backups: make a free check at https://healthchecks.io (period 1 day, grace 2 hours, your email).
         Put its ping address in `.env.backup` as `BACKUP_PING_URL=https://hc-ping.com/<id>`. Set up the
         off-site copy (item 4) first: with `.env.backup` present, its R2 values and passphrase are required.
         `backup.sh` pings it at the end of every nightly run, or `<address>/fail` when a step fails.
         No ping in time (cron stopped, server off) also sends the email.
   ii.   Check it once: `./backup.sh` by hand, then the check shows "up" with the time.
   iii.  The site: a free uptime check (e.g. UptimeRobot) on `https://twins.kjsindia.com/api/health/ready`
         every 5 minutes, alert by email on any answer that isn't 200 (503 when the background jobs have
         stopped, 500 when the database is down).



## 6. Using Neon (or another hosted Postgres) instead of the db container

1. Put the hosted address in `.env` as `DATABASE_URL` (and `MIGRATION_DATABASE_URL` for the direct one).
   Create a limited app user there too, with the rights in `db/grants.sql`.

2. Remove the `db` service from the compose file, and the `depends_on: db` under backend.

3. `backup.sh` dumps through the `db` container, so change step 1 to:

   ```bash
   docker run --rm postgres:17-alpine pg_dump "<direct postgres:// address>" -Fc > "$db_file.tmp"
   ```



## 7. If something goes wrong

1. API won't start, log says `config.unsafe_for_production`: fix the value it names in `.env`.

2. Website shows "Something went wrong" everywhere: `logs backend`. Usually the database.

3. Everyone gets "too many requests": nginx is not passing the visitor IP. Check
   `proxy_set_header X-Forwarded-For` is still in `nginx/default.conf` (backlog A45).

4. Upload fails with 413: the file is bigger than `client_max_body_size` in `nginx/default.conf`.

5. Disk full: `docker system df`, then `docker image prune` and check `/srv/kjs/backups`.
