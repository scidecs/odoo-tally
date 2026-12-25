# -*- coding: utf-8 -*-
"""Regression tests for the accounting, GST, stock and audit-trail defects found
by the live Tally -> Odoo month-end tie-out of 2026-12-12."""
from odoo.tests import TransactionCase, tagged

from ..services import tally_xml_parser
from ..services.sync_engine import SyncEngine


@tagged("post_install", "-at_install")
class TestTallyAccountingControls(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["tally.instance"].search([("active", "=", True)]).write({"active": False})
        cls.instance = cls.env["tally.instance"].create({
            "odoo_role": "full",  # these tests cover Odoo keeping the books
            "name": "Controls Test Tally",
            "company_id": cls.env.company.id,
            "tally_company": "Controls Co",
            "auto_post": True,
            "direct_auto_pull": False,
            "tally_ledger_index": '{"controls customer": {"party": true, "tax": false, "chain": ["sundry debtors"], "parent": "Sundry Debtors"},'
                                  ' "controls sales": {"party": false, "tax": false, "chain": ["sales accounts"], "parent": "Sales Accounts"},'
                                  ' "controls fees": {"party": false, "tax": false, "chain": ["indirect incomes"], "parent": "Indirect Incomes"},'
                                  ' "controls bank": {"party": false, "tax": false, "chain": ["bank accounts"], "parent": "Bank Accounts"}}',
        })
        for entity in ("ledger", "sales", "purchase", "journal", "receipt", "payment", "account_ledger", "godown"):
            cls.env["tally.entity.config"].create({
                "instance_id": cls.instance.id, "entity": entity, "enabled": True,
                "direction": "tally_to_odoo", "source_of_truth": "tally",
            })

    def _engine(self):
        return SyncEngine(self.env, self.instance)

    def _record_for(self, guid):
        m = self.env["tally.mapping"].search([("instance_id", "=", self.instance.id), ("tally_guid", "=", guid)])
        return self.env[m.odoo_model_name].browse(m.odoo_res_id)

    def _receipt(self, guid, alterid, amount=700.0, cancelled=False):
        return {"voucher_type": "Receipt", "voucher_number": "R1", "date": "2026-09-01",
                "party_ledger": "Controls Customer", "guid": guid, "alterid": str(alterid),
                "is_cancelled": cancelled,
                "ledger_entries": [{"ledger": "Controls Customer", "amount": amount},
                                   {"ledger": "Controls Bank", "amount": -amount}]}

    def _audit_trail_on(self):
        company = self.env.company
        for fname in ("restrictive_audit_trail", "check_account_audit_trail"):
            if fname in company._fields:
                company[fname] = True
                return True
        return False

    def test_tally_receipt_posts_to_the_bank_ledger_account(self):
        """Tally has no outstanding stage: Cash/Bank must tie to Tally at once."""
        self._engine().process_vouchers([self._receipt("ctl-rcpt-bank", 10)])
        payment = self._record_for("ctl-rcpt-bank")
        self.assertEqual(payment._name, "account.payment")
        journal = payment.journal_id
        self.assertTrue(payment.move_id, "a Tally receipt must always have a journal entry")
        self.assertEqual(payment.outstanding_account_id, journal.default_account_id)
        bank_line = payment.move_id.line_ids.filtered(lambda l: l.account_id == journal.default_account_id)
        self.assertAlmostEqual(bank_line.balance, 700.0)

    def test_receipt_edit_and_cancel_keep_the_audit_trail(self):
        """Edits and cancellations must work with the restrictive audit trail,
        which Indian companies are required to keep."""
        self._audit_trail_on()
        engine = self._engine()
        engine.process_vouchers([self._receipt("ctl-rcpt-audit", 20)])
        payment = self._record_for("ctl-rcpt-audit")
        move = payment.move_id
        name = move.name
        self._engine().process_vouchers([self._receipt("ctl-rcpt-audit", 21, amount=900.0)])
        self.assertEqual(self._record_for("ctl-rcpt-audit"), payment)
        self.assertEqual(payment.amount, 900.0)
        self.assertEqual(payment.move_id, move)
        self.assertEqual(move.name, name, "an edit must not renumber the receipt")
        self.assertEqual(move.state, "posted")
        self._engine().process_vouchers([self._receipt("ctl-rcpt-audit", 22, amount=900.0, cancelled=True)])
        self.assertIn(payment.state, ("canceled", "cancel"))
        self.assertTrue(move.exists(), "a posted entry is cancelled, never deleted")
        self.assertEqual(move.state, "cancel")

    def test_sales_voucher_without_party_is_a_journal_entry(self):
        rec = {"voucher_type": "Sales", "voucher_number": "S9", "date": "2026-09-01",
               "party_ledger": "", "guid": "ctl-sale-noparty", "alterid": "30",
               "inventory_entries": [],
               "ledger_entries": [{"ledger": "Controls Bank", "amount": -250.0},
                                  {"ledger": "Controls Fees", "amount": 250.0}]}
        result = self._engine().process_vouchers([rec])
        self.assertEqual(result["sales"]["errors"], 0)
        move = self._record_for("ctl-sale-noparty")
        self.assertEqual(move._name, "account.move")
        self.assertEqual(move.move_type, "entry")
        self.assertEqual(move.state, "posted")
        self.assertAlmostEqual(sum(move.line_ids.mapped("debit")), 250.0)

    def test_tally_gst_tax_gets_the_localisation_report_tags(self):
        """A Tally-named GST tax keeps its own account but must carry the GST
        report tags, or Odoo's GST returns leave the invoice out."""
        Tag = self.env["account.account.tag"]
        base_tag = Tag.create({"name": "+Ctl Base CGST", "applicability": "taxes",
                               "country_id": self.env.ref("base.in").id})
        tax_tag = Tag.create({"name": "+Ctl CGST", "applicability": "taxes",
                              "country_id": self.env.ref("base.in").id})
        group = self.env["account.tax.group"].create({"name": "CGST", "company_id": self.env.company.id})
        # As in Odoo's Indian chart: the CGST component has no use of its own and
        # sits inside a sale group tax.
        loc_tax = self.env["account.tax"].create({
            "name": "4.5% CGST S", "amount": 4.5, "amount_type": "percent", "type_tax_use": "none",
            "tax_group_id": group.id, "company_id": self.env.company.id,
        })
        self.env["account.tax"].create({
            "name": "9% GST S", "amount": 9.0, "amount_type": "group", "type_tax_use": "sale",
            "children_tax_ids": [(6, 0, loc_tax.ids)], "company_id": self.env.company.id,
        })
        for line in loc_tax.invoice_repartition_line_ids | loc_tax.refund_repartition_line_ids:
            line.tag_ids = [(6, 0, (base_tag if line.repartition_type == "base" else tax_tag).ids)]
        tally_tax = self._engine()._find_or_create_tax("Ctl Output CGST 4.5%", tax_type="sale")
        self.assertNotEqual(tally_tax, loc_tax, "each Tally ledger keeps a tax of its own")
        tags = tally_tax.invoice_repartition_line_ids.mapped("tag_ids")
        self.assertIn(base_tag, tags)
        self.assertIn(tax_tag, tags)
        self.assertEqual(tally_tax.tax_group_id, group)
        # Its own Duties & Taxes account is kept.
        acc = tally_tax.invoice_repartition_line_ids.filtered(lambda l: l.repartition_type == "tax").account_id
        self.assertEqual(acc.name, "Ctl Output CGST 4.5%")
        # A different component is never borrowed.
        sgst = self._engine()._find_or_create_tax("Ctl Output SGST 4.5%", tax_type="sale")
        sgst_tags = sgst.invoice_repartition_line_ids.mapped("tag_ids")
        self.assertNotIn(base_tag, sgst_tags)
        self.assertNotIn(tax_tag, sgst_tags)

    def test_stock_follows_tally_closing_quantity_and_value(self):
        """Opening godown allocations must not become on-hand stock, and the
        item is valued at Tally's closing value."""
        product = self._engine()._upsert_stock_item({
            "name": "Ctl Valve", "base_uom": "Nos", "guid": "ctl-valve",
            "rate": 1000.0, "quantity": 98.0, "opening_balance": 100.0,
            "closing_balance": 98.0, "closing_value": 117600.0,
            "batch_allocations": [{"godown": "Main Location", "batch": "Primary Batch", "qty": 100.0}],
        })
        self.assertEqual(product.with_company(self.env.company).qty_available, 98.0)
        self.assertAlmostEqual(product.standard_price, 1200.0)

    def test_godown_named_stock_is_not_merged_into_main_location(self):
        engine = self._engine()
        warehouse = self.env["stock.warehouse"].search([("company_id", "=", self.env.company.id)], limit=1)
        engine.process_inbound_batch("godown", [{"name": "Main Location", "guid": "ctl-gd-main", "alterid": "40"}])
        result = engine.process_inbound_batch("godown", [{"name": warehouse.lot_stock_id.name, "guid": "ctl-gd-stock", "alterid": "41"}])
        self.assertEqual(result["errors"], 0)
        loc = self._record_for("ctl-gd-stock")
        self.assertTrue(loc)
        self.assertNotEqual(loc, warehouse.lot_stock_id)
        self.assertEqual(loc.location_id, warehouse.lot_stock_id)

    def test_entity_configuration_opens_a_form(self):
        action = self.env.ref("tally_integration.action_tally_entity_config")
        self.assertIn("form", action.view_mode.split(","))
        self.assertTrue(self.env.ref("tally_integration.view_tally_entity_config_form"))

    def test_party_named_like_the_company_never_overwrites_its_address(self):
        """A Tally party called like the Odoo company must get its own partner:
        overwriting the company's address breaks GST place of supply."""
        company_partner = self.env.company.partner_id
        company_partner.write({"city": "Controls City", "street": "1 Controls Road"})
        result = self._engine().process_inbound_batch("ledger", [{
            "name": company_partner.name, "parent": "Sundry Debtors",
            "guid": "ctl-party-company", "alterid": "50", "address": "", "state": ""}])
        self.assertEqual(result["errors"], 0)
        self.assertEqual(company_partner.city, "Controls City")
        self.assertEqual(company_partner.street, "1 Controls Road")
        party = self._record_for("ctl-party-company")
        self.assertTrue(party)
        self.assertNotEqual(party, company_partner)

    def test_custom_chart_gst_tax_gets_the_indian_report_tags(self):
        """Without Odoo's GST taxes in the chart, the Indian GST report tags
        themselves are used, so GST returns still include Tally invoices."""
        base_tag = self.env.ref("l10n_in.tax_tag_base_igst", raise_if_not_found=False)
        tax_tag = self.env.ref("l10n_in.tax_tag_igst", raise_if_not_found=False)
        if not (base_tag and tax_tag):
            self.skipTest("Indian localisation not installed")
        self.env["account.tax"].search([("name", "ilike", "IGST"),
                                        ("company_id", "=", self.env.company.id)]).write({"active": False})
        tax = self._engine()._find_or_create_tax("Ctl Output IGST 28%", tax_type="sale")
        lines = tax.invoice_repartition_line_ids | tax.refund_repartition_line_ids
        self.assertEqual(lines.filtered(lambda l: l.repartition_type == "base").tag_ids, base_tag)
        self.assertEqual(lines.filtered(lambda l: l.repartition_type == "tax").tag_ids, tax_tag)
        tds = self._engine()._find_or_create_tax("Ctl TDS 194C", tax_type="purchase")
        self.assertFalse(tds.invoice_repartition_line_ids.mapped("tag_ids"),
                         "TDS is not a GST component and gets no GST tags")

    def test_tally_stock_value_is_booked_at_month_end(self):
        """Tally values stock periodically. Odoo must show the same stock on the
        balance sheet and the same profit, month by month."""
        if any(getattr(c, "property_valuation", False) == "real_time"
               for c in self.env["product.category"].search([])):
            self.skipTest("perpetual valuation in this database")
        inst = self.instance
        inst.write({"post_stock_valuation": True, "tally_books_from": "2026-04-01",
                    "tally_opening_stock_value": 1000.0, "tally_closing_stock_value": 1600.0})
        self._engine().process_vouchers([self._receipt("ctl-stock-month", 60)])  # dated 2026-09-01
        self._engine()._sync_stock_valuation()
        Move = self.env["account.move"]
        company = [("company_id", "=", self.env.company.id)]
        opening = Move.search([("ref", "=", "TALLY-OPENING-STOCK")] + company)
        closing = Move.search([("ref", "=like", "TALLY-CLOSING-STOCK-%"),
                               ("ref", "not like", "-REV")] + company)
        self.assertEqual(len(closing), 1)
        reversal = Move.search([("ref", "=", closing.ref + "-REV")] + company)
        self.assertEqual(opening.state, "posted")
        self.assertEqual(str(opening.date), "2026-04-01")
        stock_acc = opening.line_ids.filtered(lambda l: l.debit).account_id
        self.assertAlmostEqual(sum(opening.line_ids.filtered(lambda l: l.account_id == stock_acc).mapped("balance")), 1000.0)
        self.assertGreaterEqual(str(closing.date), "2026-09-30", "at the latest month end with activity")
        self.assertEqual(closing.date.day, (closing.date.replace(day=28) + __import__("datetime").timedelta(days=4)).replace(day=1).__sub__(__import__("datetime").timedelta(days=1)).day)
        self.assertAlmostEqual(sum(closing.line_ids.filtered(lambda l: l.account_id == stock_acc).mapped("balance")), 600.0)
        self.assertEqual((reversal.date - closing.date).days, 1)
        # Stock on the balance sheet at that month end equals Tally's closing stock.
        lines = self.env["account.move.line"].search([
            ("account_id", "=", stock_acc.id), ("parent_state", "=", "posted"), ("date", "<=", closing.date)])
        self.assertAlmostEqual(sum(lines.mapped("balance")), 1600.0)
        # A new closing value amends the same entry instead of adding one.
        inst.tally_closing_stock_value = 1500.0
        self._engine()._sync_stock_valuation()
        self.assertEqual(len(Move.search([("ref", "=", closing.ref)] + company)), 1)
        self.assertAlmostEqual(sum(closing.line_ids.filtered(lambda l: l.account_id == stock_acc).mapped("balance")), 500.0)

    def test_company_contact_is_never_pushed_to_tally_as_a_party(self):
        self.env["tally.entity.config"].search([("instance_id", "=", self.instance.id),
                                                ("entity", "=", "ledger")]).write({"direction": "both"})
        company = self.env["res.company"].create({"name": "Ctl Sister Company"})
        self.env.company.partner_id.write({"street": "2 Controls Road"})
        Queue = self.env["tally.sync.queue"]
        for partner in (company.partner_id, self.env.company.partner_id):
            self.assertFalse(Queue.search_count([("odoo_model_name", "=", "res.partner"),
                                                 ("odoo_res_id", "=", partner.id)]))
        customer = self.env["res.partner"].create({"name": "Ctl Real Customer", "customer_rank": 1})
        self.assertTrue(Queue.search_count([("odoo_model_name", "=", "res.partner"),
                                            ("odoo_res_id", "=", customer.id)]))

    def test_guided_setup_connects_and_imports_in_order(self):
        """Connect to Tally: check the connection, fill the company, seed the
        entities and run the import in one guided flow."""
        from unittest.mock import patch
        Instance = type(self.env["tally.instance"])
        pulls = []

        def fake_pull(inst, include_vouchers=True):
            pulls.append((inst.id, include_vouchers, inst.history_from))
            return 7

        wizard = self.env["tally.onboarding"].create({
            "name": "Ctl Guided", "tally_host": "10.0.0.9", "tally_port": 9000,
            "tally_company": False, "configure_indian_localization": False})
        self.assertEqual(wizard.instance_id, self.instance,
                         "one connection per company: the wizard continues the existing one")
        with patch.object(Instance, "_tally_open_companies",
                          lambda inst: [("Ctl Books Pvt Ltd", __import__("datetime").date(2026, 4, 1))]):
            wizard.action_check_connection()
        self.assertEqual(wizard.state, "options")
        inst = wizard.instance_id
        self.assertEqual(inst.tally_company, "Ctl Books Pvt Ltd")
        self.assertEqual(str(inst.tally_books_from), "2026-04-01")
        self.assertEqual(str(wizard.history_from), "2026-04-01")
        with patch.object(Instance, "_direct_pull", fake_pull):
            wizard.action_start()
        self.assertEqual(wizard.state, "done")
        self.assertEqual(pulls, [(inst.id, True, inst.history_from)])
        self.assertTrue(inst.last_pull)
        entities = set(inst.entity_config_ids.filtered("enabled").mapped("entity"))
        self.assertTrue({"ledger", "sales", "receipt", "opening_balance"} <= entities)
        self.assertIn("7 records imported", wizard.result_html)

    def test_guided_setup_names_the_open_companies_on_a_wrong_name(self):
        from unittest.mock import patch
        Instance = type(self.env["tally.instance"])
        wizard = self.env["tally.onboarding"].create({
            "name": "Ctl Wrong", "tally_company": "Not Open Co"})
        with patch.object(Instance, "_tally_open_companies", lambda inst: [("A Co", None), ("B Co", None)]):
            wizard.action_check_connection()
        self.assertEqual(wizard.state, "connect")
        self.assertFalse(wizard.connection_ok)
        self.assertIn("A Co, B Co", wizard.connection_message)

    # ------------------------------------------------ GST rates on item lines
    def _item_invoice(self, guid, items, taxes, ledgers=()):
        """Import a sales voucher with item lines ``(amount, rate details)`` through the parser."""
        import json
        index = json.loads(self.instance.tally_ledger_index)
        for led in list(taxes) + list(ledgers):
            index[led.lower()] = {"party": False, "tax": True, "chain": ["duties & taxes"], "parent": "Duties & Taxes"}
        self.instance.tally_ledger_index = json.dumps(index)
        heads = "".join
        body = heads(
            "<ALLINVENTORYENTRIES.LIST><STOCKITEMNAME>Controls Item</STOCKITEMNAME><RATE>%s/Nos</RATE>"
            "<AMOUNT>%s</AMOUNT><ACTUALQTY> 1 Nos</ACTUALQTY><BILLEDQTY> 1 Nos</BILLEDQTY>"
            "<ACCOUNTINGALLOCATIONS.LIST><LEDGERNAME>Controls Sales</LEDGERNAME><AMOUNT>%s</AMOUNT>"
            "</ACCOUNTINGALLOCATIONS.LIST>%s</ALLINVENTORYENTRIES.LIST>" % (a, a, a, heads(
                "<RATEDETAILS.LIST><GSTRATEDUTYHEAD>%s</GSTRATEDUTYHEAD><GSTRATE>%s</GSTRATE></RATEDETAILS.LIST>" % r
                for r in (("CGST", rate / 2), ("SGST/UTGST", rate / 2), ("IGST", rate), ("Cess", 0))))
            for a, rate in items)
        total = sum(a for a, _r in items) + sum(taxes.values())
        body += "<LEDGERENTRIES.LIST><LEDGERNAME>Controls Customer</LEDGERNAME><AMOUNT>%s</AMOUNT></LEDGERENTRIES.LIST>" % -total
        body += heads("<LEDGERENTRIES.LIST><LEDGERNAME>%s</LEDGERNAME><AMOUNT>%s</AMOUNT></LEDGERENTRIES.LIST>" % x
                      for x in taxes.items())
        root = tally_xml_parser.parse_tally_xml_root(
            '<ENVELOPE><VOUCHER VCHTYPE="Sales"><GUID>%s</GUID><ALTERID>900</ALTERID><DATE>20260901</DATE>'
            "<VOUCHERTYPENAME>Sales</VOUCHERTYPENAME><VOUCHERNUMBER>%s</VOUCHERNUMBER>"
            "<PARTYLEDGERNAME>Controls Customer</PARTYLEDGERNAME><ISINVOICE>Yes</ISINVOICE>%s</VOUCHER></ENVELOPE>"
            % (guid, guid, body))
        self._engine().process_vouchers(tally_xml_parser.parse_vouchers_from_xml(root))
        move = self._record_for(guid)
        self.assertAlmostEqual(move.amount_total, total, places=2)
        return move

    def _tax_by_account(self, move):
        out = {}
        for line in move.line_ids.filtered("tax_line_id"):
            out[line.account_id.name] = round(out.get(line.account_id.name, 0.0) - line.balance, 2)
        return out

    def test_item_gst_rate_uses_the_vouchers_tax_ledgers(self):
        """TallyPrime sends CGST 9, SGST 9 and IGST 18 on each item: GST must be Odoo tax."""
        taxes = {"Ctl Output CGST 9%": 90.0, "Ctl Output SGST 9%": 90.0}
        move = self._item_invoice("ctl-gst-local", [(1000.0, 18)], taxes)
        self.assertAlmostEqual(move.amount_tax, 180.0, places=2)
        self.assertEqual(self._tax_by_account(move), taxes)
        self.assertEqual(len(move.invoice_line_ids), 1, "GST is not an invoice line")

    def test_item_gst_rate_interstate(self):
        move = self._item_invoice("ctl-gst-inter", [(1000.0, 18)], {"Ctl Output IGST 18%": 180.0})
        self.assertEqual(self._tax_by_account(move), {"Ctl Output IGST 18%": 180.0})

    def test_item_gst_rates_mixed_and_exempt(self):
        taxes = {"Ctl Output CGST 9%": 90.0, "Ctl Output SGST 9%": 90.0,
                 "Ctl Output CGST 2.5%": 5.0, "Ctl Output SGST 2.5%": 5.0}
        move = self._item_invoice("ctl-gst-mixed", [(1000.0, 18), (200.0, 5), (300.0, 0)], taxes)
        self.assertAlmostEqual(move.amount_tax, 190.0, places=2)
        self.assertEqual(self._tax_by_account(move), taxes)

    def test_item_gst_rate_with_a_ledger_that_has_no_rate(self):
        """One "Output CGST" ledger for every rate: a tax per rate, one account."""
        taxes = {"Ctl Output CGST": 95.0, "Ctl Output SGST": 95.0}
        move = self._item_invoice("ctl-gst-norate", [(1000.0, 18), (200.0, 5)], taxes)
        self.assertAlmostEqual(move.amount_tax, 190.0, places=2)
        self.assertEqual(self._tax_by_account(move), taxes)
        self.assertEqual(sorted(set(move.line_ids.tax_line_id.mapped("amount"))), [2.5, 9.0])

    def test_item_gst_that_odoo_cannot_reproduce_keeps_tallys_lines(self):
        taxes = {"Ctl Output CGST 9%": 77.0, "Ctl Output SGST 9%": 77.0}
        move = self._item_invoice("ctl-gst-odd", [(1000.0, 18)], taxes)
        self.assertEqual(move.amount_tax, 0.0)
        self.assertEqual(set(move.invoice_line_ids.mapped("name")) - {"Controls Item"}, set(taxes))

    # ------------------------------------------------ who keeps the books
    def _guided(self, role, **vals):
        from unittest.mock import patch
        Instance = type(self.env["tally.instance"])
        wizard = self.env["tally.onboarding"].create(dict({
            "name": "Ctl Role", "tally_company": "Controls Co", "configure_indian_localization": False,
            "connection_ok": True, "odoo_role": role}, **vals))
        with patch.object(Instance, "_direct_pull", lambda inst, include_vouchers=True: 3):
            wizard.action_start()
        return wizard

    def test_guided_setup_asks_who_keeps_the_books(self):
        self.instance.entity_config_ids.unlink()
        self.instance.odoo_role = "operational"
        fresh = self.env["tally.onboarding"].create({"name": "Ctl Role"})
        self.assertFalse(fresh.odoo_role, "a first set-up must be answered, not assumed")
        wizard = self._guided("operational")
        self.assertIn("vouchers and opening balances were not imported", wizard.result_html)
        self.assertNotIn("No errors and nothing quarantined", wizard.result_html)
        self.assertEqual(self.env["tally.onboarding"].create({"name": "Again"}).odoo_role, "operational")

    def test_guided_setup_switches_directions_with_the_role(self):
        """A connection first set up with Tally keeping the books must import once Odoo keeps them."""
        self.instance.entity_config_ids.unlink()
        self.instance.odoo_role = "operational"
        self._guided("operational")
        rows = {c.entity: c for c in self.instance.entity_config_ids}
        self.assertEqual(rows["sales"].direction, "odoo_to_tally")
        rows["receipt"].write({"direction": "both", "source_of_truth": "bidirectional"})
        wizard = self._guided("full")
        self.assertEqual(self.instance.odoo_role, "full")
        self.assertEqual((rows["sales"].direction, rows["sales"].enabled), ("tally_to_odoo", True))
        self.assertTrue(rows["journal"].enabled)
        self.assertEqual(rows["receipt"].direction, "both", "a direction set by hand is kept")
        self.assertNotIn("ot imported", wizard.result_html)
        rows["purchase"].enabled = False
        self.assertIn("Purchase", self._guided("full").result_html.split("Not imported")[1].split("</li>")[0])
