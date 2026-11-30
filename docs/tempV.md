# Session notes (Vineet)

One subheading per task. Moved into the shared docs after the PR merges (see `docs/prompt.md` section 7).

## 30 Nov: host nginx (branch chore/host-nginx)

1. Done on the server: `server_tokens off;` in `/etc/nginx/nginx.conf`. Checked from outside: `Server: nginx`, no
   version in the headers or error pages (ZAP SEC-04).

2. Already there: `X-Forwarded-For $remote_addr` and `X-Forwarded-Proto $scheme`, so R121.i needs no server change.
   `$remote_addr` replaces what a visitor sends; `$proxy_add_x_forwarded_for` would add to it.

3. The config is now in `deploy/host-nginx/`, and `deploy/README.md` section 1 is updated (R118.iii).

4. For the backlog (host nginx, not changed here):

   i.    `proxy_read_timeout 60s`, but the Docker nginx allows Excel and lead-file imports 120 s: one the API takes over a
         minute to answer fails at the host nginx first.
   ii.   No `Upgrade` / `Connection` headers for WebSockets: add them before chat is switched on.
   iii.  HSTS, COOP and CORP are in `nginx/security-headers.conf` but missing on live (checked 30 Nov). Guess: the
         Docker nginx still has the old file. Recreate that container after the deploy and check again.

5. Still to check: real visitor IPs in the Docker nginx log.

## 30 Nov: Cloudflare and the visitor's IP (branch docs/cloudflare-real-ip)

1. Review of #153: `deploy/README.md` 1.iv only mentioned the Docker nginx. New 1.v: the host nginx needs
   `set_real_ip_from` (Cloudflare's ranges) and `real_ip_header CF-Connecting-IP`.

2. 1.iv said to remove the `CF-Connecting-IP ""` line in `nginx/default.conf`. Not needed: the IP arrives in
   `X-Forwarded-For`. Docs only, nothing changed or tested on the server.
