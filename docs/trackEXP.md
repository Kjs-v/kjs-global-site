# KJS India Platform: Plan and Progress

A simple version of our project plan for the KJS team.

Last updated: 10 Dec 2026.



---------------------------------------------------------------------------------------------------

## 1. What we are building

One website with three parts:

1. Public website

   B2B buyers (retailers, distributors, importers, brands wanting private label) browse our products, ask for
   price sheets and samples, and chat with Koko, our AI assistant. Every enquiry is saved as a lead.


2. Employee portal

   Staff mark attendance, see their tasks and leads, and work on order boards.


3. Admin console

   The admin approves staff, assigns work, tracks orders and deadlines, and sees reports built from real data.



---------------------------------------------------------------------------------------------------

## 2. Key dates

1. Coding started: Mon 26 Oct 2026 (planned). All features were ready early, on 24 Oct.

2. Website scope frozen: Fri 6 Nov 2026

3. Go-live: Tue 1 Dec 2026 ✅ (planned for Fri 11 Dec, moved earlier after testing)

4. Latest acceptable go-live was Fri 18 Dec 2026 (not needed)



---------------------------------------------------------------------------------------------------

## 3. The plan

1. 26 Oct to 7 Nov: build everything for launch (website, employee portal, admin console).

   ✅ Done. All features built and tested on a laptop (24 Oct).


2. From 9 Nov: KJS sends real data (products, staff, holidays, FAQs). We load it and adjust.

   ⬜ Waiting on KJS.


3. November: production setup (our Hostinger server, web address, email, file storage, backups).
   Live for testing at https://twins.kjsindia.com since 23 Nov.

   🟨 Live on the Hostinger server. Email, the backup check and real data are still to finish.


4. 23 to 30 Nov: testing with the KJS team, fixes.

   ✅ Done.


5. Tue 1 Dec: go-live 🚀 (planned for Fri 11 Dec)

   ✅ Done. The site is live at https://twins.kjsindia.com.


6. From 1 Dec: support for the KJS team and improvements.

   🟨 In progress.


7. 2027 (Stage 2): buyer database, outreach emails, quotes, partner dashboard, more languages.


Status marks: ✅ done, 🟨 in progress, ⬜ not started, ⚠️ at risk



---------------------------------------------------------------------------------------------------

## 4. Decisions made

1. Website technology: Next.js (best for Google search ranking).

2. Languages: English at launch; other languages added later.

3. User roles: 5 starting roles plus a super admin. The admin can add roles and choose what each one may do
   (Dec 2026).

4. Reports: built-in charts from real data at launch.

5. Database and hosting: free cloud database during development; production runs on a Hostinger
   server rented for KJS (live at https://twins.kjsindia.com since 23 Nov).

6. Images and files: Cloudflare storage (R2).

7. Enquiry form: visitors browse freely; the form appears only when they ask for a price sheet, sample or quote.

8. AI assistant (Koko): low-cost AI provider during development; final choice tested before go-live.

9. Domain (web address): https://twins.kjsindia.com.



---------------------------------------------------------------------------------------------------

## 5. What we need from KJS

1. Logo, brand colours, factory and product photos, first offers.  (by 2 Nov)

2. Product list: categories, pack sizes, minimum order, certifications, best sellers.  (by 2 Nov)

3. Employee list and holiday list 2026–27.  (by 9 Nov)

4. Server access and an IT contact.  (early Nov)

5. WhatsApp Business verification started (for alerts).  (as soon as possible, takes 1–2 weeks)

6. FAQs and policies for Koko.  (by 13 Nov)

7. Order steps, who receives deadline alerts, and 2 or 3 sample requirement files.  (by 20 Nov)

8. Confirm the partner programme offer (commission, referral link) shown on the Partners page.  (before go-live)

9. Email account for sending notifications (SMTP details).  (before testing)

10. Buyer lists to work through (Excel), one product category per row.  (before testing)



---------------------------------------------------------------------------------------------------

## 6. Updates from Vineet

Add changes here, newest at the bottom, like this:

   [update: what it refers to, date] the change

1. [update: Roles, 23 Oct] Removed the Manager role. Admin and Employee only.

2. [update: Roles, 3 Dec] Roles are back: 5 starting roles plus a super admin, and the admin can add more.



---------------------------------------------------------------------------------------------------

## 7. Progress notes

1. 23 Oct

   First working version on a laptop. The public website uses the real KJS logo, photos, videos and text from
   kjsindia.com. Visitors can send enquiries or chat with the AI assistant (it answers in their language and never
   quotes prices). Staff can sign up; the admin approves them and chooses what each person may do. Every change
   is recorded in a history log that cannot be edited.


2. 24 Oct

   Every feature planned for launch now works on a laptop and passed a full test run in a real browser.

   i.    Website: price sheet, spec sheet, sample and quote requests (asked once, then remembered), offers strip,
         WhatsApp button, partner programme page, private-label builder.
   ii.   Employees: check-in and out with weekly hours and missed-punch requests, "receiving tasks" switch,
         tasks, leads with response timers, automatic work batches, order boards, notifications, profile.
   iii.  Admin: all leads, approvals in one place, team attendance, order boards with deadline alerts,
         automatic assignment, products with photos, website text and offers editor, AI assistant facts and
         chat history, charts, settings.
   iv.   Next: production setup, real data from KJS.


3. 25 Oct

   The setup for the server is ready: it installs the whole system with one command, makes a backup every
   night, and can be updated or rolled back safely. We tested a full "backup, lose data, restore" exercise and
   everything came back. Nothing on the server is open to the internet; visitors arrive through Cloudflare.
   Next: we need the server, an IT contact and the web address to put it live.


4. 28 Oct

   The new home page is ready: a catalogue of 58 KJS products with pictures, search, a category menu and an
   enquiry list buyers can send in one go. Our development database moved from the USA to Singapore, so pages
   that read data answer several times faster from India.


5. 30 Oct

   The home page now suggests products to returning visitors, and product cards appear with a short animation
   as visitors scroll. Staff now see a loading spinner when they log in; if the server is slow or down, they
   get a clear message with "Try again" and "Log out" instead of an endless wait. Next: a sidebar that slides
   in and out, partner page updates, best-seller offers, and country and phone-code pickers with flags.

6. 31 Oct

   The staff menu is now hidden until staff click the menu button; it slides in, and the next click hides it.
   On phones it slides over the page and closes with a tap outside it. The home page is shorter: the
   capabilities list and the "250+ products" line are gone (the capability pages are still linked at the bottom
   of every page).

7. 2–3 Nov

   Website: the partner page now says "Referral partner" and shows only real information. The home page can
   show a "Best sellers" row and an "Up to X% OFF" badge on products, but only for products KJS staff mark
   in the admin (nothing shows until then). Every phone field has a country code picker with flags, and the
   forms have a country picker. Staff portal: a new look in the KJS charcoal and gold, a clearer start page,
   a tidier menu, and a safe "Log out" button.

8. 5–7 Nov

   Website: a fresher home page in the KJS gold and charcoal, product cards that grow when the mouse is on
   them, and a friendly "Let's connect" WhatsApp invitation that appears at most three times per visit.
   Staff portal: a Lead Management section (one list of contacts with all their enquiries, notes and tasks,
   and leads staff add themselves), a form for the admin to create staff accounts, and a cleaner attendance
   page with one menu instead of two.

9. 6–9 Nov

   Website: pictures now load from Cloudflare's storage, which is faster for visitors and lighter for our
   server. Staff portal: order boards got a big upgrade. The owner of a board adds and removes people and marks
   a head for each step; everyone on the board can update it. Files open right in the page (PDF, Excel, Word,
   pictures), side by side or full screen. A History tab shows every change, and nobody can edit it. The plan
   (dates, steps, their order) can be changed any time, unless the owner locks it.

10. 9 Nov

   Getting ready for real data. Every night the system now keeps an encrypted copy of the database and of all
   uploaded files in a separate, protected place, so a broken server or a mistaken delete loses nothing.
   Attendance hours are always counted from the real punches. Login is safer against attacks, but the office
   is never blocked by its own staff. If the email server is down, no email is lost. Staff screens show a
   clear message with "Try again" instead of loading for ever.

11. 23 Nov

   The site is live for testing at https://twins.kjsindia.com on our Hostinger server. The KJS team started testing.

12. 28–30 Nov

   Laptop monitoring: while staff are checked in, their laptop activity is shown in the portal. Staff can take
   a break, and a break pauses the monitoring.

13. 1 Dec

   Go-live 🚀, ten days earlier than planned.

14. 3–4 Dec

   The new website replaced the old one (the old offers strip and home slides are gone). The admin arranges each
   page in a new Website builder. Roles: 5 starting roles plus a super admin. Chat is on for everyone. Auto
   Mailing: staff write and send emails from inside the portal. The Lead Harvester was removed.

15. 7 Dec

   The Employees window: lists of staff, team trees, who is absent today, and birthdays.

16. 10 Dec

   The staff portal has a new, cleaner look, with a quick search (Ctrl + K). Batches and order boards are
   built but switched off for now.

17. 13 Dec

   One Leads page. Website, Koko and staff-typed enquiries are one list with a filter, and each buyer is one row,
   even when they wrote several times. Giving a buyer to a colleague gives all their enquiries, and new ones from
   the same buyer go straight to that colleague. Leads no longer have their own response timers: deadlines run on
   tickets.

18. 14 Dec

   Chat got an upgrade: search, profile icons, a dot showing who is online, on a break or offline, emoji
   reactions, "is typing…", files and pictures, an emoji picker, and a click on a person shows their profile. The
   Activity log now shows 10 rows a page with page numbers.

19. 15 Dec

   When someone @mentions you, the portal now plays a short sound, the bell shakes and the tab title blinks, even
   if you are in another window. You get reminders if you forget to punch in or out, and before a ticket is due.
   Every morning and evening a short summary of your day appears in the bell. A new "KJS Bot" chat keeps all your
   notifications, lets managers approve or reject requests right there, and answers /today, /leaves, /tickets,
   /leads and /hours.

20. 22 Dec

   A TV in the office can now show today's numbers, sales, support and who is working on what, with pop-ups for urgent
   things. Each ticket has one person responsible; others can follow it. The ticket list is simpler and works on a
   phone. Adding a lead needs only any two details. The Permissions box now also shows what a person's role gives them.

21. 23 Dec

   Leave now has two approvals: your manager, then HR. You can ask for a half day, add a document, cancel, or change
   the dates. HR has a new Leave page for leave types, rules, balances, a calendar and a report. Leave balances start
   on a date HR picks. The team attendance report can be seen on screen before downloading. "My activity" now shows
   your breaks.

22. 24 Dec

   KJS Bot can now do work for you. Press the round button at the bottom right and write what you need: "raise a ticket",
   "take leave on the 28th", "what is due today?". It shows you what it will save, and saves only when you press Confirm, or
   it shows you how to fill in the form yourself. It can do only what you are allowed to do. It is being tried by the admins
   first. The menu can now be pinned open or hidden. When the system has an error, the admins get an email.

23. 29 Dec

   The staff portal has a dark mode (on your Profile page), and your photo shows instead of your initials. If you leave a form
   half-filled, it is still there when you come back. Tickets: the time limit stops while a ticket is on hold, and files can be
   added when you raise one. Breaks are limited to one hour a day. The Meetings button is switched off.

   For admins: send an announcement to all staff and see who has read it, add a year's holidays from an Excel file, and lock,
   unlock or restore a laptop. Permissions are shown in 8 simple groups. New Lead finder page: the buyers our lead agent finds
   can be worked on and sent to the portal.
