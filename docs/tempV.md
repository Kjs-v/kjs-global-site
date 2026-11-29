# Session notes (Vineet)

One subheading per task. Moved into the shared docs after the PR merges (see `docs/prompt.md` section 7).

## 29 Nov: UI redesign research and designs (branch docs/ui-redesign-research)

1. Research: how Alibaba, IndiaMART, TradeIndia, Global Sources, Made-in-China, ThomasNet and food/ingredient makers (ofi, Kerry, Ingredion, CCL, Crosby Foods) design their sites and seller portals. Full report: `reports/B2B export platform UI patterns.md`; notes: `research_notes/B2B export platform UI patterns/` (both local, not committed).
2. Main findings:
   1. Our home page order already matches the big platforms (search, categories, quote prompt, proof).
   2. Biggest gap: product pages lack export facts: lead time, price signal, Incoterms, port, HS code, shelf life, carton and container load, per-product certificates, ingredients/nutrition, labelled TDS/COA/SDS downloads, a photo gallery.
   3. The public site's dark header/footer and six pop-ups look busy; credible makers use white, information-first pages, one accent colour.
   4. Portal: leads are split over four menu items; no team reply-time number, no reply templates, no board view, no bulk assign or CSV export; auto-assign should skip absent staff.
3. Designs (3 canvases, white background, ink text, gold only for main buttons and badges, green for certificates):
   1. Public website: home, product range, product detail (export facts block, documents, certificates), private label (5 dated stages + 10-question brief), quote/sample form, partners, contact.
   2. Employee portal: my day, one leads inbox (list + detail + reply templates + SLA), tasks (list and board), add lead, attendance, profile, login.
   3. Admin portal: overview, team inbox, approvals, users, products editor (with the new export fields), website, Koko, reports, settings.
4. Facts KJS must give before building: capacity, lead times, MOQs, sample policy, port, payment terms, HS codes, shelf life, carton/container data, FSSAI licence, Halal/Kosher (if held), FDA registration (if true). Shown as [PLACEHOLDERS] in the designs.
5. Nothing built yet. Next: pick which screens to build first (suggested: product detail export block + product admin fields, then the white header/footer).
6. For backlog (fold as new item R128, "UI add-ons, after launch" 🟢 after go-live): build the redesign in small PRs, and first ask KJS for these facts (one set per product):
   1. Ordering: minimum order quantity; sample policy (free or paid, days to ship); lead time from order to dispatch; a price range we may show, or "price on request"; payment terms.
   2. Shipping: Incoterms offered (FOB, CIF, EXW); port of dispatch; HS code per product; countries already exported to.
   3. Product facts: shelf life; storage; pack sizes; units per carton, carton size and weight; cartons per 20 ft and 40 ft container; ingredients and allergens; a spec sheet PDF shown without a form.
   4. Proof: certificate list with copies and expiry dates, and which certificate covers which product; factory capacity per month; year started, factory size, team size; 4–6 photos per product; factory photos or a short video; client logos or testimonials (with permission).
   5. Private label: MOQ for private label; time from brief to first production; what the client can choose (recipe, flavour, pack).
   6. Design changes (no KJS input needed): white header and footer, drop the ticker and most pop-ups, export facts block and photo gallery on product pages; portal: one leads inbox, reply templates, team reply-time number, board view, bulk assign, CSV export.
