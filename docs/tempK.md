# Session notes (Kunal)

One subheading per task. Moved into the shared docs after the PR merges (see `docs/prompt.md` section 7).

## Activity log in pages + "Read more" (14 Dec 2026, branch feat/audit-pages)
- Asked by Kunal's ticket #11 ("decrease the content shown, add page numbers 1, 2, 3...n").
- New config/audit.ini: page_size = 10 (5 to 100), AuditIni in ini_models.py. No migration.
- New route GET /admin/audit/page?page=N -> {rows, total, page, page_size} (audit.view + audit area), logic in
  audit_service.page. The old GET /admin/audit stays (the dashboard's Recent activity card uses it).
- Frontend moved into features/audit/ (ActivityLog, Details, pages.ts, api.ts, index.ts); the app page is thin.
  Page numbers: first, last, current +-1, "…" for gaps, Previous/Next. Details cell shows 2 lines, "Read more" /
  "Show less" only when it is longer (measured, so it follows the window width).
- Tests: backend/tests/test_audit_page.py (size from config, newest first, no repeats, past the end, page 0
  refused) + /admin/audit/page in test_permissions.py; admin.test.mjs (pageNumbers).
- Not done: backend tests NOT run (Docker / kjs_test_db not on this laptop); no look in a browser.
  Frontend: 258/260 pass; the 2 failing (file preview) need `npm install` (read-excel-file missing locally).

## Chat PR 1: sidebar search, profile icons, status dots (14 Dec 2026, branch feat/chat-sidebar-presence)
- Plan (3 PRs, agreed 14 Dec): 1 sidebar + icons + dots (this), 2 typing + emoji reactions, 3 files + emoji
  picker (built-in list, no package). GIFs: not wanted.
- Status: online = chat page open (a chat_hub connection), break = open break on TODAY's attendance, offline =
  neither; break beats online. Only people who share a chat with you (GET /chat/presence). Live `presence` event
  when the first tab connects / last closes, and from the break start/end and check-out routes; the page also
  re-asks every presence_refresh_seconds (config/chat.ini, 60) for the rest (a job closing a break).
- Chat list: `last` (text cut to preview_chars = 80, one line; deleted = no text), time, "You:" / first name.
  Search box filters chats and lists colleagues without a DM ("Start a chat").
- Profile icons: initials on a colour per person (no staff photos yet: Avatar.tsx is the one place to add them).
- No migration. chat_service.py and ini_models.py may not grow (allow-list): new code in services/chat_sidebar.py,
  ChatIni moved to core/config/ini_chat.py. If the audit PR (#124) merges first, ini_models.py's import lines
  conflict (both add one): keep both imports.
- Tests: backend/tests/test_chat_sidebar.py (who is listed, outsider sees nothing, break today vs earlier day,
  live online/offline with 2 tabs, break push, preview cut, deleted preview); notices.test.mjs (initials,
  colours, search, times).
- Not done: backend tests not run here (no Docker); no look in a browser. Same limit as live chat: one API process.

## Chat PR 2: typing and emoji reactions (14 Dec 2026, branch feat/chat-typing-reactions, on top of PR 1)
- Migration 0062 (was 0061 until main took that number): chat_reactions (message, person, emoji; unique). Run `alembic upgrade head` after merging.
- Reactions: POST /chat/messages/{id}/reactions {emoji}, DELETE ...?emoji= (services/chat_reactions.py). Anyone in
  the chat; outsider = 404; deleted message / archived chat = 409; emoji only (no letters, digits, spaces; max 16
  chars); reaction_kinds_max kinds per message; reactions_per_minute per person; live `reaction` event; listed
  with messages as [{emoji, user_ids}]. Quick picker: 👍 ❤️ 😂 😮 😢 🙏 (PR 3 adds the full list).
- Typing: the page sends {"type": "typing", "channel_id"} over the WebSocket, at most once per typing_send_seconds;
  the server checks membership, keeps the same pace, pushes `typing` to the others; shown typing_show_seconds
  (or until their message comes). Hard stop MAX_TYPING_FRAMES = 60 per 30 s (chat_hub.py, not ini: security).
- MessagePane.tsx split (it was near 400 lines): MessageRow.tsx, Composer.tsx, ChatDetails.tsx (pure move).
- Tests: backend/tests/test_chat_reactions_typing.py; notices.test.mjs (pruneTyping, typingText, reactedBy).
- Not done: backend tests not run here (no Docker); no look in a browser.

## Chat PR 3: files and emoji picker (14 Dec 2026, branch feat/chat-files-emoji, on top of PR 2)
- Migration 0063 (was 0062): chat_messages.file_ids (JSONB, default []). Run `alembic upgrade head` after merging.
- chat_service.py split (it was on the file-size allow-list): messages moved to services/chat_messages.py (pure
  move); chat_service.py is now 396 lines and off the allow-list. test_admin_bell checks both files.
- Files: services/chat_files.py. Upload = a private draft (owner "chat_draft", id "<chat>.<me>": only me, member,
  not archived; pictures shrunk and EXIF/GPS removed like profile photos). Send moves it to owner "chat" (id = the
  chat): members read it, others 404, nobody asks to delete it. A message carries only my live drafts of that chat
  (locked while moved, so a double send can't use one twice), at most files_per_message (chat.ini, 10). Text may be
  empty with files. Deleting the message moves its files back to the sender's drafts. Deleted (approved) files
  are left out. Drafts never sent stay in storage (later: a clean-up job).
- Code review (14 Dec): the first version let every member list and open unsent files, showed approved-deleted
  files as broken pictures, let any member ask to delete others' files, kept GPS in photos, and dropped a file
  pasted while a message was sending (Composer now removes only the sent ones). All fixed as above.
- Page: 📎 button, drag and drop, paste a screenshot; files upload at once and show as chips; pictures inside the
  chat (PNG, JPG, WebP, GIF; click = full size), other files as a card with Open / Download.
- Emoji: our own list (emoji.ts, 6 groups, ~260; no package), picker in the message box (😊) and "＋" in reactions.
  Every emoji passes the server's clean_emoji (checked 14 Dec). GIFs: only as uploaded files (no GIF search, by choice).
- Tests: backend/tests/test_chat_files.py; notices.test.mjs (files helpers, emoji list).
- Not done: backend tests not run here (no Docker); no look in a browser. `npm run build` passes.

## Chat PR 4: profile panel (14 Dec 2026, branch feat/chat-profile, on top of PR 3)
- Click someone's icon or name (messages, DM header, a group's People list): their profile opens on the right
  (phone: full screen). ✕, Escape or a click outside closes it. "Message" opens a DM; "Reports to" opens the manager.
- GET /chat/people/{id} (services/chat_people.py), any logged-in staff: name, job title, department, manager,
  email, phone, employee code, photo. Phone and email for every colleague: decided by Kunal 14 Dec. Nothing else
  (no birthday, role, attendance). Disabled / waiting / unknown = 404.
- Photo: newest profile picture (owner "user", not deleted), shown in the panel only; initials elsewhere (by choice).
- No migration. Tests: backend/tests/test_chat_people.py; notices.test.mjs (telHref).
- Not done: backend tests not run here (no Docker); no look in a browser. `npm run build` passes.
- 14 Dec: the shared Neon dev database was upgraded 0060 -> 0062 (chat_reactions table, chat_messages.file_ids) to
  test the chat branches locally; Kunal approved. Tell Vineet. Both changes only add things (code on main ignores
  them); undo: `alembic downgrade 0060`.
- CI fixes (14 Dec): live tests skip keep-alive pings (tests/helpers/chat.py next_event; a ping came first on the
  slow CI machine), chat_reactions added to app/clean_test_data.py (and chat / chat_draft files to its file list),
  chat and chat_draft added to the file owners in test_registered_jobs.py.
- CI fix 2 (14 Dec): the "offline" dot was never sent in tests: Starlette's TestClient cancels the socket handler
  right after the close, and the awaited announce() in `finally` was cancelled with it (a server restart could do
  the same). Now chat_sidebar.announce_later runs it as its own task. Shown with a stand-alone Starlette app.
