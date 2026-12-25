# Odoo Tally Integration (Tally Prime connector for Odoo 18, 19 and 20)

This is the installable Odoo addon from the
[Scidecs Odoo–TallyPrime Integration](https://github.com/scidecs/odoo-tally) repository.

It provides configurable, two-way synchronization of accounting and inventory masters and
vouchers between Odoo and TallyPrime through the Tally XML gateway (port 9000). Direct and
outbound-only agent deployments are supported. The addon includes durable outbound work, stable
identity mappings, source-of-truth policy, echo suppression, audit logs, and inbound poison-record
quarantine.

The software is free under LGPL-3. Optional implementation, migration, training, support, and
customization services are available from Scidecs; no paid activation is required.

| Odoo | Module version | Branch |
|---|---|---|
| 18.0 Community / Enterprise | 18.0.1.4.0 | [`18.0`](https://github.com/scidecs/odoo-tally/tree/18.0) |
| 19.0 Community / Enterprise | 19.0.1.4.0 | [`19.0`](https://github.com/scidecs/odoo-tally/tree/19.0) |
| 20.0 Community / Enterprise | 20.0.1.4.0 | [`20.0`](https://github.com/scidecs/odoo-tally/tree/20.0) (PostgreSQL 16+) |

Releases are validated against TallyPrime. Tally.ERP 9 exposes the same XML gateway; validate
Tally.ERP 9 companies in UAT before go-live.

## What's new in 1.4.0 (25 December 2026)

- GST on imported item invoices is recorded as Odoo tax when Tally sends a GST rate on the items. Before, it
  arrived as plain invoice lines: totals were right, but Odoo's tax reports missed it. Vouchers imported
  earlier are not changed until they are altered in Tally.
- *Connect to Tally* asks who keeps the books and names everything that was not imported.
- An administrator is asked once, after an install or upgrade from Apps, for an update contact. *Skip* sends
  no contact details.

## What's new in 1.3.9 (24 December 2026)

- When an update is available, each administrator gets one to-do in Odoo with the download link and
  steps. It is removed after the upgrade.

## What's new in 1.3.8 (20 December 2026)

- Store page contact buttons now work (email button, WhatsApp QR code), and Settings and the last
  step of *Connect to Tally* link to a free first consultation.

## What's new in 1.3.7 (20 December 2026)

- Apps Store page: free first consultation and contact details (scidecs.com/contact, WhatsApp
  +91 80951 95951, hello@scidecs.com); no change to how the module works.

## What's new in 1.3.6 (20 December 2026)

- Clearer Apps Store listing (summary, description and FAQ); no change to how the module works.

## What's new in 1.3.5 (20 December 2026)

- The usage report also carries the names of the Odoo companies and of the Tally company each
  connection is linked to, and a renamed company is reported within the hour.

## What's new in 1.3.4 (20 December 2026)

- Update alerts: the Tally connection and Settings show when a newer version or a critical fix is
  waiting, and a critical fix is posted to the connection's chatter.
- Optional registration for critical bug alerts by email and phone / WhatsApp.
- A daily usage report to Scidecs makes the alerts possible; see
  [Usage reporting and update alerts](#usage-reporting-and-update-alerts) for what it contains and
  how to turn it off.

## What's new in 1.3.3 (16 December 2026)

- Quantities are never assumed: zero-quantity invoice lines and blank Stock Journal lines move nothing.
- Stock Journals move stock in the right direction. Earlier versions swapped the two godowns; see the
  [changelog](CHANGELOG.md) before you upgrade.
- Stock Journals handle several godowns, consumption, losses and production.
- Cost centres and products shared between companies import correctly.

## What's new in 1.3.2 (16 December 2026)

- Stock kept in Tally follows sales, purchases and Stock Journals entered in Tally on the next sync.
- Units such as "kg" and categories such as "All" no longer stop a new product from reaching Tally.
- A stock difference is logged once, not on every sync.

## What's new in 1.3.1 (16 December 2026)

- A Tally stock-item import no longer sets stock in Odoo to zero or to an outdated quantity after
  purchases, sales or counts made in Odoo. Differences appear in the sync log with both quantities.
- A quantity missing from Tally's export leaves stock unchanged instead of being read as zero.
- Products whose stock is kept only in Tally still follow Tally, including sold-out items.

Stock that an earlier version already set to zero is not restored automatically; see the changelog.

## What's new in 1.3.0 (12 December 2026)

An accounting-assurance release. A live TallyPrime company was imported into Odoo 18, 19 and 20
with the Indian chart and Odoo's restrictive audit trail on, and every ledger was compared with
Tally at each month end of the financial year.

**New**

- **Connect to Tally** (*Tally Prime > Connect to Tally*): a guided first set-up. It checks the
  connection, finds the company open in TallyPrime, asks for the company's State, sets up Indian
  localisation and imports the chart, masters, opening balances and vouchers in order, then
  shows a summary.
- **Book Tally Stock Value**: Tally's opening and month-end closing stock are booked in Odoo, so
  the balance sheet and profit match Tally. On for new connections, off for existing ones until
  you switch it on.
- GST report tags on every Tally tax, with Odoo's Indian chart or any other chart, so Odoo's GST
  reports include Tally invoices.
- **Test Connection** names the companies open in Tally when the configured one is not.

**Fixed**

- Tally receipts and payments now post to the Cash/Bank ledger, so Cash and Bank match Tally.
- Edits and cancellations of receipts and payments work under the restrictive audit trail and
  keep the entry and its number.
- Sales and purchase vouchers without a party are imported as journal entries.
- A Tally party named like your company no longer overwrites the company's address.
- Stock quantities and costs follow Tally's closing figures; godowns are not merged into the
  warehouse stock location.
- Odoo 20: no more quarantined account groups or duplicate bank journals.

**Validation:** 61 automated tests on each of Odoo 18, 19 and 20. On all three, 61 of 61 Tally
ledgers equal Odoo at all 12 month ends, nothing quarantined, every GST tax tagged, and closing
stock and profit for the year equal to Tally's.

## What's new in 1.2.0 (29 September 2026)

A data-integrity release. Every fix was reproduced against a live TallyPrime gateway first.

**New**

- Odoo 20 support, alongside Odoo 18 and 19 from one code base.
- Tally's own identity (GUID, voucher number, revision) is read back after every push, so
  documents are never imported twice.
- Vouchers are pulled by Tally revision and date instead of the Day Book, so back-dated entries
  are no longer missed.
- Reset to draft, cancel and delete in Odoo become a cancellation in Tally; posting again restores
  the voucher.
- **Push Existing Odoo Data** for companies that already run Odoo before connecting Tally.
- Payments are re-sent after reconciliation so Tally bill-wise references match Odoo.
- Automatic upgrade of mappings created by earlier releases.

**Fixed**

- Duplicate invoices and bills in Odoo after pushing them to Tally.
- Editing or cancelling a voucher by number could change a different voucher type with the same
  number.
- Opening balances imported on the wrong side (debit/credit).
- Party, tax and journal lines counted twice when Tally returned both ledger lists.
- SGST mapped onto the CGST tax, and imported GST posted to Sales/Purchases instead of the tax
  accounts.
- Parties under custom Sundry Debtors/Creditors sub-groups imported as general ledger accounts.
- Orders and delivery/receipt notes imported as invoices; custom voucher types misrouted.
- Cash sales and direct expense payments assigned to contacts named "Cash" or after the expense.
- Renames in either system creating a second master instead of renaming it.
- Tally edits and cancellations not applied to posted Odoo documents.
- Multi-company imports using another company's accounts.
- Unique safeguards missing on Odoo 19, and duplicate master names stopping the Tally XML server.

**Validation:** 48 automated tests pass on each of Odoo 18, 19 and 20. A live matrix of four
onboarding scenarios (both systems new, Tally already in use, Odoo already in use, two companies)
on all three versions ran 12 times with 45 ledger-balance audits and zero differences.

The full history is in [CHANGELOG.md](CHANGELOG.md).

## Usage reporting and update alerts

Once a day, and right after install, upgrade, a change of the alert contact or a renamed Odoo or
Tally company (within the hour), the module sends Scidecs:

- an install ID (a SHA-256 hash of the database UUID) and the Odoo address (`web.base.url`);
- the names of the Odoo companies, the main company's country, the number of companies and of
  internal users;
- the name of the Tally company each connection is linked to (from 1.3.5);
- the Odoo version and edition and the module version;
- per Tally connection: mode, state, inventory mode, educational mode, last pull date and record
  counts (mappings, failed, quarantined, synced today);
- the alert name, email and phone, only if someone entered them.

It never sends accounting, customer, product or stock data, Tally host or port, agent tokens or
passwords. The answer is the latest version and the bug notices that apply to the installed one.

Turn it off in *Settings > Tally Prime > Usage Reporting & Update Alerts*. Off also stops the
update alerts and the administrators' update to-do (from 1.3.9). Questions: hello@scidecs.com.

## Upgrading from an earlier release

1. Back up the Odoo database and the Tally company.
2. Replace the module and upgrade **Odoo Tally Integration** from Apps (or run Odoo with
   `-u tally_integration`). Existing mappings are converted automatically.
3. If you use the on-premise agent, replace it with `agent/tally_agent.py` from this release.
   Older agents still connect but do not receive the voucher-pull and identity fixes.
4. Decide on **Book Tally Stock Value** (connection > Sync Policy). It stays off on connections
   that existed before 1.3.0.
5. Run **Sync Now** once and review the sync log before re-enabling scheduled sync.

## Installation

1. Add `tally_integration` to the addons path of your Odoo 18, 19 or 20 server.
2. Update the Apps list and install **Odoo Tally Integration**.
3. In TallyPrime, press F1 > Settings > Connectivity, set *TallyPrime acts as* to Server (or Both)
   on port 9000, and open the company.
4. In Odoo, open **Tally Prime > Connect to Tally**, enter the Tally PC's address and follow the
   three steps. The first import runs in the right order and ends with a summary.
5. When Odoo is already in use, use **Push Existing Odoo Data** on the connection afterwards.
6. Use a backed-up test company for UAT and enable scheduled sync only after reconciliation passes.

## Supported entities

Account groups, general ledgers, customers/vendors, currencies, UoMs, stock groups, products,
godowns, cost centres, GST tax ledgers, opening balances, sales, purchases, credit notes, debit
notes, receipts, payments, journals, contras, and internal Stock Journal transfers.

The exact direction and authority are configured per entity. Customer-specific Tally voucher
definitions and custom TDL require UAT.

## Not included

MRP/BOM, landed costs, assets, procurement, sales/purchase orders, delivery/receipt notes, payroll,
IRN generation, E-Way Bill submission, GSTR filing, government-portal reconciliation, and
replication of bank-statement matching entries are not part of this release.

## Documentation

- [Sync integrity rules](https://github.com/scidecs/odoo-tally/blob/20.0/Docs/SYNC_INTEGRITY_RULES.md) — the verified TallyPrime behaviours the sync relies on
- [Implementation status](https://github.com/scidecs/odoo-tally/blob/20.0/Docs/IMPLEMENTATION_STATUS.md)
- [Installation and operations](https://github.com/scidecs/odoo-tally/blob/20.0/Docs/INSTALLATION_AND_OPERATIONS.md)
- [Architecture](https://github.com/scidecs/odoo-tally/blob/20.0/Docs/ARCHITECTURE.md)
- [Technical reference](https://github.com/scidecs/odoo-tally/blob/20.0/Docs/TECHNICAL_REFERENCE.md)
- [FAQ](https://github.com/scidecs/odoo-tally/blob/20.0/Docs/FAQ.md)
- [Support model](https://github.com/scidecs/odoo-tally/blob/20.0/Docs/SUPPORT_AND_CONSULTING.md)

Contact: [hello@scidecs.com](mailto:hello@scidecs.com)<br>
License: LGPL-3
