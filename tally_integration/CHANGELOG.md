# Changelog

All notable public changes to the Scidecs Odoo–TallyPrime integration are documented here.

## 1.4.0 (18.0.1.4.0 / 19.0.1.4.0 / 20.0.1.4.0) — 2026-12-25

### Fixed

- **GST on imported item invoices:** when Tally sent a GST rate on the item lines, CGST, SGST and IGST were
  imported as ordinary invoice lines. The invoice total and the ledger balances were right, but the invoice
  showed no tax, so Odoo's tax reports missed it. GST is now recorded as Odoo tax on the account of its Tally
  ledger. This includes invoices with several rates or exempt items, and tax ledgers without a rate in their
  name when the item carries one. If Odoo cannot reproduce Tally's tax to the paisa, the exact Tally lines are
  still kept, as before.
- **Guided import on Odoo Community:** *Connect to Tally* assumed that Tally keeps the books, skipped vouchers
  and opening balances, and still reported "No errors". It now asks *Who keeps the books?*, and the result
  names everything that was not imported and why.
- Changing the answer in *Connect to Tally* now also changes the sync directions that belong to it. Directions
  you set yourself are kept.

Vouchers imported by an earlier version are not changed by the upgrade. A voucher is imported again when it is
next altered in Tally. To correct older invoices, ask hello@scidecs.com first if the GST period is already filed.

### Added

- After an install or upgrade from Apps, an administrator is asked once for an email or phone number for update
  alerts and set-up help. *Skip* sends no contact details and the question is not asked again. The usage report
  is separate and can be turned off in *Settings > Tally Prime*.

### Changed

- Clearer lists: wider columns in Mappings and Sync Logs, technical columns hidden until switched on, and
  "Deleted in Tally" instead of "Orphans".
- New store page and banner with current screens.

## 1.3.9 (18.0.1.3.9 / 19.0.1.3.9 / 20.0.1.3.9) — 2026-12-24

### Added

- Update to-do: when a newer version or a critical fix is out, each administrator gets one to-do per
  version in Odoo's activity menu, with the download link and the upgrade steps. It is removed after
  the upgrade and does not come back for the same version once dismissed. *Settings > Tally Prime >
  Usage Reporting & Update Alerts* turns it off with the other alerts.

### Changed

- The update notice on the connection and in Settings lists the upgrade steps in the right order.

No change to synchronisation or to what the module reports.

## 1.3.8 (18.0.1.3.8 / 19.0.1.3.8 / 20.0.1.3.8) — 2026-12-20

### Fixed

- Apps Store page: the "Book a free consultation" and WhatsApp buttons could not be clicked,
  because the store shows links to other websites as plain text. The page now offers an email
  button, a QR code that opens WhatsApp on a phone, and the phone number and contact page as text.
  The two buttons have space between them.

### Added

- *Settings > Tally Prime > Help from Scidecs*, and the last step of *Connect to Tally*, link to a
  free first consultation (contact page, WhatsApp and email). These links open normally inside
  Odoo.

## 1.3.7 (18.0.1.3.7 / 19.0.1.3.7 / 20.0.1.3.7) — 2026-12-20

### Changed

- Apps Store page: a "Get help" section with a free first consultation, three services (set-up and
  go-live, Tally to Odoo migration, support and custom work), the Scidecs contact page, WhatsApp
  and phone +91 80951 95951 and email. A short help strip near the top links to the same contacts.
- Fixed the closing banner's contact button, which showed blank on the store.

No change to how the module works.

## 1.3.6 (18.0.1.3.6 / 19.0.1.3.6 / 20.0.1.3.6) — 2026-12-20

### Changed

- Apps Store listing: the summary and description name TallyPrime, GST, India and Odoo 18, 19
  and 20 Community and Enterprise. A new FAQ explains moving a Tally company into Odoo with
  Connect & Import.
- Store page corrections: 99 automated tests per version (was 86) and Odoo 18, 19 and 20 in the
  closing banner (was Odoo 18 only).

No change to how the module works.

## 1.3.5 (18.0.1.3.5 / 19.0.1.3.5 / 20.0.1.3.5) — 2026-12-20

### Changed

- The usage report also carries the name of every Odoo company and the name of the Tally company
  each connection is linked to (per connection and as a list). A renamed Odoo or Tally company is
  reported within the hour, so Scidecs knows who to contact when a critical fix is released. The
  Tally host, port and credentials are still never sent. Turning *Usage Reporting & Update Alerts*
  off stops it.

### Validated

- 99 Odoo post-install tests on each of Odoo 18, 19 and 20, including a renamed Odoo company and a
  renamed Tally company each reported once.
- Each version reported to the live update service, then reported the new names after a rename.

## 1.3.4 (18.0.1.3.4 / 19.0.1.3.4 / 20.0.1.3.4) — 2026-12-20

Update alerts. Tally holds statutory books, and 1.3.1 to 1.3.3 fixed bugs that changed stock and
ledgers; a database left on an old version keeps those bugs. This release tells you when a fix is
waiting.

### Added

- **Update alerts.** When a newer version or a bug fix for the installed version is available, the
  Tally connection and *Settings > Tally Prime* show it at the top, red for a critical fix, with a
  link to the update. A critical notice is also posted once to each connection's chatter, so its
  followers are told.
- **Register for critical bug alerts (optional).** The import wizard and *Settings > Tally Prime >
  Updates & Critical Alerts* take a name, an email and a phone / WhatsApp number. Scidecs uses them
  only to tell you about critical fixes and new versions. Leave them empty to not register.
- **Usage reporting.** To check for updates the module reports once a day, and right after
  install, upgrade or a change of the alert contact, to Scidecs: an install ID (a hash of the
  database UUID), the Odoo address (`web.base.url`), the main company's name and country, the Odoo
  version and edition, the module version, the number of companies and internal users, per Tally
  connection its mode, state and record counts, and the alert contact if one was entered. It never
  sends accounting, customer, product or stock data, Tally addresses, tokens or passwords.
  *Settings > Tally Prime > Usage Reporting & Update Alerts > Off* stops it, and with it the update
  alerts. A failed request never affects synchronisation.

### Upgrading

- Nothing to do. The first report runs within an hour of the upgrade (job *Tally: update check and
  usage report*).

### Validated

- 97 Odoo post-install tests on each of Odoo 18, 19 and 20, including when reports are sent, what
  they contain, the Off switch, a failed request, and that a notice is posted only once.
- Each version reported to the live update service and received the notices for an older version.

## 1.3.3 (18.0.1.3.3 / 19.0.1.3.3 / 20.0.1.3.3) — 2026-12-16

Quantities are taken from Tally and sent to Tally as they are, never assumed.

### Corrected

- An Odoo invoice line with quantity 0 was sent to Tally as quantity 1. It is no longer sent.
- A Tally invoice item entered by amount only was imported as one unit of the product. It is now an
  amount line without a product. Where Odoo's price precision cannot carry Tally's amount (100 for 3
  units), the real quantity is kept and the difference goes on a rounding line.
- **Stock Journals were synchronised backwards.** A transfer from godown A to B in Tally arrived in Odoo
  as B to A, and the reverse for transfers sent to Tally. Totals were right, quantities per godown
  were not.
- Stock Journals also:
  - A quantity spread over several godowns goes to each of them, not all to the first one.
  - A line without a quantity moves nothing and is named in the sync log. Before, it was skipped
    silently, or moved to the godown of another item.
  - Consumption, losses and production are recognised. Products whose stock follows Tally take them
    over with the closing balance. For products whose stock is kept in Odoo they are booked against
    the production or inventory adjustment location. Products with automated valuation follow the
    existing *Adjust Automated-Valuation Stock* option.
  - Two journals with the same narration are no longer taken for one.
  - A change or cancellation in Tally after the transfer was done in Odoo is reported in the log.
- Cost centres could not be imported (*Invalid field account.analytic.plan.company_id*).
- Products shared by several companies were assigned to one company by the import, which failed with
  *company inconsistencies* when they had optional products. They now stay shared.
- Products were treated as services when their name contained "fee" inside another word, as in
  "Coffee", and received no stock.

### Upgrading

- Transfers already synchronised are not changed. The upgrade lists them in the sync log: check their
  quantities per godown in Odoo and in Tally, and correct them with a transfer where needed.
- Records quarantined by these errors stay in quarantine. Press *Retry Quarantined* on the Tally
  connection after the upgrade.

### Validated

- 86 Odoo post-install tests on each of Odoo 18, 19 and 20.
- Live TallyPrime on each version: transfers in both directions, one quantity split over two godowns,
  production, consumption and loss, checked against Tally's own closing balances; invoices by amount
  only, with unit prices that do not divide evenly, and with a zero-quantity line; cost centres.
- The stock scenarios of 1.3.2 and the month-end tie-out repeated on each version: every ledger equal
  at all 12 month ends, closing stock and profit equal to Tally's.

## 1.3.2 (18.0.1.3.2 / 19.0.1.3.2 / 20.0.1.3.2) — 2026-12-16

Completes the stock corrections of 1.3.1.

### Corrected

- Stock kept in Tally now follows sales, purchases and Stock Journals entered in Tally on the next
  synchronisation. Before, Odoo kept the old quantity until the stock item itself was edited in
  Tally, because a voucher does not change the item's revision number (AlterID).
- Units whose name and formal name are the same, such as "kg", were rejected by Tally (*DUPLICATE
  ORIGINAL NAME*), and so were the products that use them. They are now accepted.
- A product in a category that came with Odoo, such as "All", was rejected because the stock group
  did not exist in Tally. A product now brings its missing stock groups with it, parents first.
- Units and stock groups that Tally already holds are no longer sent back each time a product is.

### Changed

- A stock difference between Tally and Odoo is logged once, and again only when a quantity changes.
- *Server-side AlterID Delta* no longer applies to stock items. Their closing balance, and the total
  used for *Book Tally Stock Value*, need every item.

### Upgrading

- The first synchronisation after the upgrade corrects products whose stock is kept in Tally and had
  fallen behind. Stock changed in Odoo is not touched.

### Validated

- 74 Odoo post-install tests on each of Odoo 18, 19 and 20.
- Live TallyPrime on each version: purchases and sales in Odoo, bills and invoices sent to Tally,
  sales and purchases entered only in Tally, items edited and sold out in Tally, new Odoo products
  with units and categories unknown to Tally, and a repeated import. All quantities as expected,
  no synchronisation errors.
- The month-end tie-out of 1.3.0 repeated on each version: every ledger equal at all 12 month ends,
  closing stock and profit equal to Tally's.

## 1.3.1 (18.0.1.3.1 / 19.0.1.3.1 / 20.0.1.3.1) — 2026-12-16

Stock-protection release. Recommended for every company that receives or delivers goods in Odoo.

### Corrected

- A Tally stock-item import could set on-hand stock in Odoo to zero, or to an outdated quantity,
  after purchases and sales had been processed in Odoo. Receipts and deliveries are not sent to
  Tally as stock movements (Tally learns the quantity from the posted bill or invoice), so Tally's
  balance can be behind Odoo's. It no longer replaces Odoo's quantity once a product has receipts,
  deliveries, manufacturing, scrap or a manual count in Odoo. A difference is written to the sync
  log as a warning that shows both quantities.
- A quantity that is missing from Tally's export was read as zero. It now leaves stock unchanged.
  An empty or zero closing balance is how Tally reports a sold-out item: it still clears stock
  that came from Tally, and never stock changed in Odoo.

### Unchanged

- Products whose stock is kept only in Tally continue to follow Tally's closing balance.

### Upgrading

- The upgrade records the current quantity of products that were created from Tally as their
  starting point. Nothing is adjusted.
- Quantities that an earlier version already set to zero are not restored automatically. Find the
  inventory adjustments in *Inventory > Reporting > Moves History* and correct the affected
  products with a physical count.

### Validated

- 68 Odoo post-install tests on each of Odoo 18, 19 and 20, including importing masters, buying and
  selling in Odoo and synchronising again with a missing, empty, zero, opening-only and outdated
  Tally quantity.
- The upgrade from 1.3.0 on a database imported from TallyPrime, followed by a saved TallyPrime
  export of 48 stock items (13 of them nil): all 48 quantities equal Tally.

## 1.3.0 (18.0.1.3.0 / 19.0.1.3.0 / 20.0.1.3.0) — 2026-12-12

Accounting-assurance release. A live TallyPrime company was imported into Odoo 18, 19 and 20 with
the Indian chart of accounts and Odoo's restrictive audit trail switched on, and every Tally ledger
was compared with Odoo at each month end from April 2026 to March 2027. Every defect below was
found that way and is now covered by an automated test.

### Added

- **Connect to Tally** guided setup (*Tally Prime > Connect to Tally*). It checks the gateway,
  lists the companies open in TallyPrime and fills in the company name, reads the books-from
  date, asks for the company's State, sets up Indian localisation, seeds the entity
  configuration and runs the first import in dependency order (chart, masters, opening
  balances, vouchers). A summary then lists anything that needs attention. Nothing is written
  to Tally during the import.
- The Tally instance form shows one main action at a time: **Connect & Import** until the first
  import, then **Sync Now**. The individual pull and set-up steps remain available in developer
  mode.
- **Test Connection** confirms that the configured company is open in TallyPrime, names the open
  companies when it is not, and sets the instance Online or Offline.
- **Book Tally Stock Value**: the opening stock on the books-from date and the closing stock at
  the latest month end (reversed the next day), so stock on Odoo's balance sheet and the profit
  for the period match Tally's. Skipped automatically when Odoo's real-time valuation is used.
  On for new connections; connections that existed before the upgrade keep it off until it is
  switched on.
- GST report tags on Tally tax ledgers, so Odoo's GST reports include Tally invoices. Tags are
  copied from the matching GST tax of Odoo's Indian chart (same component, rate, use and reverse
  charge), or taken from the Indian GST report tags when the company uses another chart. Each
  Tally tax keeps its own Duties & Taxes account.
- The Indian localisation step loads the Indian chart of accounts on a company that has no
  entries yet, and warns when the company has no State.
- A warning in the sync log when Tally carries a stock value with no quantity.
- Entity configuration rows open in a form.

### Corrected

- Tally receipts and payments posted to Odoo's Outstanding Receipts/Payments account instead of
  the Cash or Bank ledger, so Cash and Bank never matched Tally. They now post straight to the
  journal's account through a "Tally" payment method.
- Editing a Tally receipt renumbered it, and on Odoo 20 could move it to another journal; Odoo 20
  created a second bank journal for a Tally bank ledger.
- Editing or cancelling a receipt or payment failed with Odoo's restrictive audit trail, which
  Indian companies must keep. Payments are now cancelled, never deleted.
- Sales and purchase vouchers without a party ledger were quarantined; they are imported as
  journal entries.
- A Tally party named like the Odoo company overwrote the company's own address and broke GST
  place of supply on every invoice. Company and user contacts are never matched to Tally parties
  and never pushed to Tally as party ledgers.
- Stock items took Tally's opening batch allocations as on-hand stock and the standard rate as
  cost. Quantities now follow Tally's closing balance and cost its closing value.
- A godown named like the warehouse stock location was merged into it; new godowns are created
  under the company's own warehouse.
- Odoo 20: account groups, which Odoo 20 no longer has, were quarantined. That entity is now off.

### Upgrading

1. Back up the Odoo database and the Tally company.
2. Upgrade the module (`-u tally_integration`).
3. Decide on **Book Tally Stock Value** (Tally instance > Sync Policy). It stays off on existing
   connections. Switch it on when Odoo should show Tally's stock value and you do not already
   book closing stock yourself.
4. Run **Sync Now** once and review the sync log.

### Validated

- 61 Odoo post-install tests on each of Odoo 18, 19 and 20.
- Live TallyPrime company imported on Odoo 18, 19 and 20 with the Indian chart and the
  restrictive audit trail on: 61 of 61 ledgers equal to Tally at all 12 month ends, nothing
  quarantined, all 12 GST taxes tagged, closing stock in the books equal to Tally's (₹606,170),
  profit for the year equal to Tally's.
- Edits and cancellations of sales, purchases and receipts under the audit trail keep the entry
  and its number.
- The guided setup run end to end against the live company.

### Known limits

- Godown-wise quantities follow Tally's vouchers. TallyPrime's stock item master does not give a
  closing quantity per godown, so the remainder of an item's closing quantity is kept in the
  main stock location.
- The closing-stock entry is booked at the latest month end at each sync. When a whole year is
  imported at once, earlier month ends show the opening stock value; every month synced from
  then on keeps its own closing value.
- Odoo's own stock moves and cost of goods sold are not created from Tally vouchers: Tally values
  stock periodically, and the closing-stock entry mirrors that.

## 1.2.0 (18.0.1.2.0 / 19.0.1.2.0 / 20.0.1.2.0) — 2026-09-29

Data-integrity release. Every item below was reproduced against a live TallyPrime gateway before
it was fixed; the verified TallyPrime behaviours are documented in
[Sync Integrity Rules](Docs/SYNC_INTEGRITY_RULES.md).

### Added

- Odoo 20 support (unified `ir.access` security, API renames, PostgreSQL 16+), alongside 18 and 19
  from one code base.
- Identity binding after every push: Tally's GUID, MasterID, AlterID and voucher number are read
  back and stored, so pulled read-backs are never imported as new documents.
- Voucher collection pull by AlterID (and by date on first sync) replacing the Day Book export.
- Odoo reset-to-draft, cancel and delete mirrored as Tally cancellations; re-posting restores.
- "Push Existing Odoo Data" onboarding for companies that already run Odoo.
- Accounting fingerprint and field gating so Tally-owned records are only written back on real edits.
- Payments re-sent after reconciliation so Tally bill-wise references match.
- Upgrade migration for identity rows created by earlier releases.
- Agent relay protocol: Odoo builds every Tally request; the agent is a single standard-library file.

### Corrected

- Duplicate invoices/bills in Odoo after pushing them to Tally (Tally renumbers vouchers and ignores
  supplied GUIDs).
- Voucher pull only saw Tally's current date (Day Book ignores date ranges).
- Voucher Alter/Cancel by number could change a *different* voucher type with the same number.
- Opening balances imported on the wrong side (Tally negative = debit).
- Party/tax/journal lines double counted when Tally returned both ledger lists.
- Parties under custom Sundry Debtors/Creditors sub-groups imported as general ledger accounts.
- Sales/Purchase Orders and Delivery/Receipt Notes imported as invoices; custom voucher types
  misrouted.
- Ledgers such as "Processing Fees" or "Renovation" treated as CESS/VAT tax ledgers.
- SGST ledgers mapped onto the CGST tax (halving GST); imported GST posted to Sales/Purchases.
- GST on expense ledgers and custom allocations forced into a reconciliation plug (now exact lines).
- Round-off and charge lines with inverted signs; cash sales invoiced to a contact named "Cash";
  expense payments imported as payments to a contact named after the expense.
- Journals/payments with the same narration merged into one Odoo entry.
- Renames in Odoo created a second Tally master; Tally renames created a second Odoo record.
- Tally edits and cancellations not applied to posted Odoo documents.
- Deletion reconcile flagging every Tally-origin master as deleted.
- Unique constraints silently absent on Odoo 19 (`_sql_constraints` ignored).
- Multi-company imports using the first company's account codes and partner accounts.
- Duplicate master names in one import raising a TallyPrime internal error.

### Upgrading

1. Back up the Odoo database and the Tally company.
2. Upgrade the module (`-u tally_integration`); identity rows from earlier releases are migrated
   automatically.
3. Replace the on-premise agent with `agent/tally_agent.py` from this release. Older agents still
   connect but do not receive the voucher-pull and identity fixes.
4. Run **Sync Now** once and review the sync log before re-enabling scheduled sync.

### Validated

- 48 Odoo post-install tests on each of Odoo 18, 19 and 20.
- Live TallyPrime matrix: four scenarios (both new, Tally in use, Odoo in use, two companies) on
  three Odoo versions, 12 runs and 45 ledger-balance audits with zero differences.
- On-premise agent end-to-end run and upgrade migration from 19.0.1.1.0.

## 18.0.1.0.0 — 2026-09-09

### Added

- Odoo 18 Community and Enterprise compatibility branch and target-version documentation.
- Exact-runtime Odoo 18 Enterprise clean-install, post-install, HTTP agent-route, UI, live Tally
  round-trip, fresh-database recovery, repeat-pull and bidirectional-edit validation.
- Odoo 18 compatibility guards in the release checks and an environment-selectable live-scenario
  prefix for collision-free validation runs.

### Corrected

- Replaced Odoo 19-only `models.Constraint` declarations with Odoo 18 SQL constraints.
- Restored Odoo 18 JSON controller route declarations, required stock-move names, required imported
  UoM categories and valid opening-balance equity account types.
- Existing mapped stock-item updates now use Tally `Alter` semantics, protecting hierarchy and
  other structural fields from recreate behavior.

### Validated

- 8 standalone transformation tests and 23 Odoo post-install methods / 27 framework counts passed.
- Live Tally accepted 39 outbound records with zero failures; native export matched 15/15 products.
- A blank Odoo 18 Enterprise database processed 262 inbound records, created 247 mappings and
  recovered the complete reference scenario with zero sync errors.

The Odoo 18 release details are in `Docs/ODOO18_VALIDATION_REPORT.md`.

## Store and packaging updates — September 2026

### Corrected

- Replaced affected punctuation in the Odoo Apps description with safe HTML entities after the live
  page exposed character-encoding corruption.
- Coalesced unsent stock-item changes by canonical variant. Product creation through both the normal
  Odoo `product.template` UI and the `product.product` API now produces one current queue row while
  preserving variant-level SKU and barcode events.

### Documentation

- Rebuilt the store and video hero on a strict editorial grid with the Scidecs brand mark and the
  official standard Odoo and combined TallyPrime wordmarks; corrected panel padding, alignment,
  content density and proof-strip spacing while preserving editable SVG source and asset provenance.
- Added a live-listing benchmark, visual redesign sequence, Odoo-compliant promotion boundary,
  Scidecs domain-authority strategy and phased growth measurement plan.
- Added the canonical 20-entity feature catalog, screenshot provenance catalog and a secure
  TallyPrime desktop capture checklist.
- Rebuilt the Odoo Apps description as a complete visual product tour using 28 sanitized Odoo 19
  screenshots, a landscape cover, exhaustive capability matrix and honest product boundary.
- Added 15 real, sanitized TallyPrime screenshots covering the disposable company, master data, GST
  sales and purchase, returns, receipts, payments, journal and a five-item Stock Journal transfer.
- Documented Tally screenshot provenance and privacy exclusions; unfiltered Day Book and connection
  settings were intentionally not published.
- Added a reproducible two-minute narrated explainer built around a live Odoo product creation and
  live TallyPrime arrival/detail verification, with editable narration, English subtitles and cover.
- Extended release checks to reject broken store images, missing alt text, scripts, external image
  assets, private filesystem paths and legacy project references.

## 19.0.1.1.0 — 2026-09-05

### Added

- Dedicated inbound dead-letter/quarantine model, views, ACLs, company rule and instance KPIs.
- Configurable positive failure threshold and targeted AlterID retry.
- Outbound hooks for UoM, stock group, godown, cost centre and percentage tax masters.
- Product SKU/barcode and effective-dated cost/selling-price XML support.
- Educational-mode date normalization for disposable Tally test environments.
- Full live round-trip scenario commands and machine-readable verification output.
- End-to-end architecture, technical reference, installation/operations, validation, security,
  marketing/AIDA, FAQ, support and Odoo Apps publication documentation.
- English Odoo Apps `static/description/index.html` and manifest support metadata.

### Corrected

- Inventory invoice ledger structure, accounting allocations, tax signs and voucher views.
- Stock Journal native IN/source and OUT/destination structure and Odoo 19 transfer completion.
- Zero-closing-stock parsing and repeated total-stock pull idempotency across godowns.
- Product category, SKU, cost, price, quantity and mapping fidelity on recovery.
- Payment/journal/transfer business references.
- XML attribute escaping and automated-valuation stock safety.
- Product create duplicate queue event concern with a regression proving one canonical event.
- Echo acknowledgement now resolves stale inbound failures.

### Validated

- Eight standalone XML tests.
- Fresh Odoo 19 installation and 20 post-install test methods / 22 framework counts with zero test
  failures or errors.
- Live TallyPrime scenario with 15 products, purchases, sales, both returns, CGST/SGST, receipt,
  payment, journal, internal transfer, clean recovery, repeat pull and edits in both directions.

### Release position

Ready for controlled customer UAT/pilot within the documented scope. Customer real-data, scale,
soak, network-fault and simultaneous-edit testing remain deployment gates.

## Earlier 19.0 development

- Initial Odoo 19 module, instance/entity configuration, mappings, queues, logs and onboarding.
- Native Tally XML transport/build/parse services.
- Direct and optional outbound-only agent topologies.
- Core master and voucher upserts, source policy, echo suppression and multi-company isolation.
