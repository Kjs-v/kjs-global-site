# Session notes (Nishita)

One subheading per task. Moved into the shared docs after the PR merges (see `docs/prompt.md` section 7).

## Auto Mailing inside the portal (branch feat/auto-mailing)

1. What it is: staff send bulk emails (catalogues, offers) from their own @kjsindia.com Gmail, so replies come
   back to them. The backend and database are a separate app ("KJS Mailing", repo Nishita-Shirvi/kjs_mailing),
   already live on the same VPS as its own Docker stack `kjs-mail` (code in /srv/kjs-mail/app, port 8100,
   own Postgres). Only the screens are in the portal.

2. What this branch changes (nothing else in the portal):

   i.    `frontend/src/features/mailing/`: new feature folder, a copy of the mailing app's screens. Front door
         `index.ts` exports `MailApp`. Its own scoped styles (`mailing.module.css`, all under one root class),
         its own calls to `/api/mail/*`, its own cookie (`kjs_mail_session`), its own Google sign-in. It doesn't
         use the portal's api, login or Firebase.

   ii.   `frontend/src/app/[locale]/(employee)/employee/mailing/page.tsx`: the page, inside the normal portal
         frame (sidebar, top bar).

   iii.  Employee dashboard (Today): an "Auto Mailing" button right of the greeting, opens /employee/mailing.

   iv.   `frontend/next.config.mjs`: `/api/mail/*` goes to the mail backend (`MAIL_API_URL`, default
         http://127.0.0.1:8100), above the `/api/*` rule. Needed on a PC only; on the server the host nginx does it.

   v.    `deploy/host-nginx/conf.d/kjs.conf`: the `location /api/mail/` block, the same as already live on the
         VPS (added 4 Dec, copy of the old file on the server: /etc/nginx/conf.d/kjs.conf.before-mail).

   vi.   `deploy/nginx/security-headers.conf`: `img-src` also allows https://mail.kjsindia.com (photos in the
         email preview) and https://lh3.googleusercontent.com (staff Google pictures).

3. Why no clash: no shared tables, ports, cookies, class names or routes. Nothing in the portal was called
   "mailing" before. The folder rules pass (`npm test`).

4. Not done (ideas): a module switch in `config/modules.ini` and a permission for Mailing (today every
   signed-in staff member can open the page; the mail backend itself only lets @kjsindia.com Google accounts in).
   A sidebar link could be added next to the button.

5. Checked: `npx tsc --noEmit` clean, `npm test` 148 pass, `npm run build` OK (route /employee/mailing).
   After `git pull` of main, `npm ci` was needed on this PC (main now uses the `three` package).

6. Testing on a PC: run the mail backend on port 8100 (auto_mailing repo, README), then `npm run dev` here and
   open /employee/mailing. Never send to real customers while testing ("Send test to me").

7. New terms for kb.md: "Auto Mailing", "mail backend (kjs-mail stack)".
