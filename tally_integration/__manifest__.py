# -*- coding: utf-8 -*-
{
    "name": "Odoo Tally Integration",
    "summary": "Free two-way Odoo Tally connector for TallyPrime in India: sync GST invoices, bills, payments, ledgers and stock. Odoo 18, 19, 20 Community and Enterprise",
    "description": """
Odoo Tally Integration | TallyPrime GST Connector for Odoo 18
=============================================================
A free, two-way Odoo Tally connector for Indian businesses that run Odoo 18 Community or
Enterprise (Odoo.sh or on-premise) alongside TallyPrime. Sync GST sales invoices, purchase
bills, credit and debit notes, receipts, payments, ledgers, stock items and godowns between
Odoo and Tally, or move a Tally company into Odoo with the guided Connect & Import.

The connector uses the Tally XML API (the TallyPrime gateway on port 9000), directly or through an
outbound-only agent on the office network. Tally.ERP 9 exposes the same gateway; releases are
validated on TallyPrime, so confirm Tally.ERP 9 companies in UAT first. Configure Tally-first,
Odoo-first, one-way or serialized bidirectional synchronization independently for every
supported entity.

Supported master data includes groups, general accounts, parties, units of measure, stock groups,
stock items, godowns/locations, cost centres, taxes, and currencies. Supported transactions include
sales invoices, credit notes, purchase bills, debit notes, receipts, payments, journal/contra
vouchers, and internal stock transfers.

Configure Tally-first, Odoo-first, or bidirectional ownership with serialized processing and
SHA-256 echo suppression. The module includes a durable outbound queue, token-authenticated routes
for the optional on-premise agent, and native list, pivot, and graph monitoring views.
""",
    "version": "18.0.1.4.0",
    "category": "Accounting",
    "author": "Scidecs",
    "maintainer": "Scidecs",
    "website": "https://www.scidecs.com",
    "support": "hello@scidecs.com",
    "license": "LGPL-3",
    "images": ["static/description/cover.png"],
    "depends": ["base", "mail", "account", "uom", "product", "stock", "analytic"],
    "data": [
        "security/tally_security.xml",
        "security/ir.model.access.csv",
        "security/ir_rule_data.xml",
        "data/ir_cron_data.xml",
        "data/tally_account_type_map_data.xml",
        "views/tally_instance_views.xml",
        "views/tally_entity_config_views.xml",
        "views/tally_mapping_views.xml",
        "views/tally_sync_log_views.xml",
        "views/tally_sync_queue_views.xml",
        "views/tally_inbound_dead_letter_views.xml",
        "views/tally_account_type_map_views.xml",
        "views/tally_discovered_company_views.xml",
        "views/res_config_settings_views.xml",
        "wizard/tally_onboarding_views.xml",
        "data/tally_welcome_data.xml",
        "views/tally_menus.xml",
    ],
    "application": True,
    "installable": True,
    "auto_install": False,
}
