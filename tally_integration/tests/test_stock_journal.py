# -*- coding: utf-8 -*-
"""Quantities are taken from Tally as they are: never assumed, never moved to another godown."""
from odoo.tests import tagged

from ..services.sync_engine import SyncEngine
from ..services.tally_xml_parser import parse_tally_xml_root, parse_vouchers_from_xml
from .stock_common import TallyStockCase

# TallyPrime lists the source side under INVENTORYENTRIESIN and the destination
# side under INVENTORYENTRIESOUT.
SOURCE, DESTINATION = "INVENTORYENTRIESIN.LIST", "INVENTORYENTRIESOUT.LIST"


@tagged("post_install", "-at_install")
class TestTallyStockJournal(TallyStockCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.instance.auto_post = True
        for entity in ("stock_journal", "sales", "cost_centre"):
            cls.env["tally.entity.config"].create({
                "instance_id": cls.instance.id, "entity": entity, "enabled": True,
                "direction": "both", "source_of_truth": "bidirectional"})

    def _line(self, side, item, *parts):
        """``parts`` are (godown, quantity text); None leaves the quantity out."""
        def quantity(text):
            return "" if text is None else "<ACTUALQTY>%s</ACTUALQTY><BILLEDQTY>%s</BILLEDQTY>" % (text, text)
        total = sum(float(q) for _g, q in parts) if len(parts) > 1 else parts[0][1]
        return "<%s><STOCKITEMNAME>%s</STOCKITEMNAME>%s%s</%s>" % (
            side, item, quantity(total),
            "".join("<BATCHALLOCATIONS.LIST><GODOWNNAME>%s</GODOWNNAME>%s</BATCHALLOCATIONS.LIST>" % (
                godown, quantity(text)) for godown, text in parts), side)

    def _journal(self, *lines, guid="sj-1", narration="Transfer"):
        type(self).alterid += 1
        xml = ('<ENVELOPE><VOUCHER VCHTYPE="Stock Journal"><GUID>%s</GUID><ALTERID>%s</ALTERID>'
               '<DATE>20260401</DATE><VOUCHERTYPENAME>Stock Journal</VOUCHERTYPENAME>'
               '<VOUCHERNUMBER>%s</VOUCHERNUMBER><NARRATION>%s</NARRATION>%s</VOUCHER></ENVELOPE>') % (
            guid, self.alterid, guid, narration, "".join(lines))
        result = SyncEngine(self.env, self.instance).process_inbound_batch(
            "stock_journal", parse_vouchers_from_xml(parse_tally_xml_root(xml)))
        self.assertEqual((result["errors"], result["quarantined"]), (0, 0))
        self.env.invalidate_all()
        mapping = self.env["tally.mapping"].search([
            ("instance_id", "=", self.instance.id), ("entity", "=", "stock_journal"), ("tally_guid", "=", guid)])
        return self.env["stock.picking"].browse(mapping.odoo_res_id)

    def _moves(self, picking):
        return sorted((m.product_id.name, m.quantity, m.location_id.name, m.location_dest_id.name)
                      for m in picking.move_ids)

    def _messages(self):
        return " | ".join(self.env["tally.sync.log"].search([
            ("instance_id", "=", self.instance.id), ("entity", "=", "stock_journal")]).mapped("message"))

    def test_no_quantity_moves_nothing(self):
        for number, text in enumerate((None, "", " 0 Nos", "abc")):
            picking = self._journal(self._line(SOURCE, "SJ A", ("G1", text)),
                                    self._line(DESTINATION, "SJ A", ("G2", text)),
                                    guid="blank-%s" % number)
            self.assertFalse(picking)
        self.assertIn("no quantity in Tally for SJ A", self._messages())

    def test_blank_line_is_reported_and_the_rest_moved(self):
        picking = self._journal(
            self._line(SOURCE, "SJ A", ("G1", "5")), self._line(SOURCE, "SJ B", ("G1", "")),
            self._line(DESTINATION, "SJ A", ("G2", "5")), self._line(DESTINATION, "SJ B", ("G2", "")))
        self.assertEqual(self._moves(picking), [("SJ A", 5.0, "G1", "G2")])
        self.assertIn("no quantity in Tally for SJ B", self._messages())

    def test_split_over_godowns(self):
        expected = [("SJ A", 2.0, "G1", "G2"), ("SJ A", 3.0, "G1", "G3")]
        one_line = self._journal(self._line(SOURCE, "SJ A", ("G1", "5")),
                                 self._line(DESTINATION, "SJ A", ("G2", "2"), ("G3", "3")), guid="split-1")
        self.assertEqual(self._moves(one_line), expected)
        two_lines = self._journal(self._line(SOURCE, "SJ A", ("G1", "5")),
                                  self._line(DESTINATION, "SJ A", ("G2", "2")),
                                  self._line(DESTINATION, "SJ A", ("G3", "3")), guid="split-2")
        self.assertEqual(self._moves(two_lines), expected)

    def test_same_narration_is_not_the_same_journal(self):
        lines = (self._line(SOURCE, "SJ A", ("G1", "5")), self._line(DESTINATION, "SJ A", ("G2", "5")))
        self.assertNotEqual(self._journal(*lines, guid="n-1"), self._journal(*lines, guid="n-2"))

    def test_loss_and_production_of_stock_kept_in_odoo(self):
        raw, finished = self._pull(self._closing(0), "SJ Raw"), self._pull(self._closing(0), "SJ Finished")
        self._receive(raw, 10)
        self._receive(finished, 1)
        picking = self._journal(self._line(SOURCE, "SJ Raw", ("Main Location", "2")),
                                self._line(DESTINATION, "SJ Finished", ("Main Location", "1")), guid="prod")
        self.assertEqual((raw.qty_available, finished.qty_available), (8.0, 2.0))
        self.assertEqual((picking.move_ids.location_id | picking.move_ids.location_dest_id).filtered(
            lambda l: l.usage != "internal").usage, "production")
        self._journal(self._line(SOURCE, "SJ Raw", ("Main Location", "5")),
                      self._line(DESTINATION, "SJ Raw", ("G2", "4")), guid="loss")
        self.assertEqual(raw.qty_available, 7.0)

    def test_consumption_is_not_counted_twice_when_stock_follows_tally(self):
        product = self._pull(self._closing(8))
        self.assertFalse(self._journal(self._line(SOURCE, "Stock Test Valve", ("Main Location", "2"))))
        self.assertEqual(product.qty_available, 8.0)
        self.assertIn("closing balance", self._messages())
        self._pull(self._closing(6))
        self.assertEqual(product.qty_available, 6.0)

    def test_change_in_tally_after_the_transfer_is_reported(self):
        for qty in ("5", "5"):
            picking = self._journal(self._line(SOURCE, "SJ A", ("G1", qty)),
                                    self._line(DESTINATION, "SJ A", ("G2", qty)))
        self.assertNotIn("was changed in Tally", self._messages())
        again = self._journal(self._line(SOURCE, "SJ A", ("G1", "3")), self._line(DESTINATION, "SJ A", ("G2", "3")))
        self.assertEqual(again, picking)
        self.assertEqual(picking.move_ids.quantity, 5.0)
        self.assertIn("was changed in Tally", self._messages())

    def _invoice(self, qty, rate, amount):
        type(self).alterid += 1
        quantity = "<ACTUALQTY>%s</ACTUALQTY><BILLEDQTY>%s</BILLEDQTY>" % (qty, qty) if qty else ""
        xml = ('<ENVELOPE><VOUCHER VCHTYPE="Sales"><GUID>inv-%(id)s</GUID><ALTERID>%(id)s</ALTERID>'
               '<DATE>20260401</DATE><VOUCHERTYPENAME>Sales</VOUCHERTYPENAME><VOUCHERNUMBER>I%(id)s</VOUCHERNUMBER>'
               '<PARTYLEDGERNAME>SJ Customer</PARTYLEDGERNAME><ISINVOICE>Yes</ISINVOICE><ALLINVENTORYENTRIES.LIST>'
               '<STOCKITEMNAME>SJ A</STOCKITEMNAME>%(q)s<RATE>%(rate)s</RATE><AMOUNT>%(amount)s</AMOUNT>'
               '</ALLINVENTORYENTRIES.LIST><LEDGERENTRIES.LIST><LEDGERNAME>SJ Customer</LEDGERNAME>'
               '<ISPARTYLEDGER>Yes</ISPARTYLEDGER><AMOUNT>-%(amount)s</AMOUNT></LEDGERENTRIES.LIST></VOUCHER>'
               '</ENVELOPE>') % {"id": self.alterid, "q": quantity, "rate": rate, "amount": amount}
        SyncEngine(self.env, self.instance).process_inbound_batch(
            "sales", parse_vouchers_from_xml(parse_tally_xml_root(xml)))
        mapping = self.env["tally.mapping"].search([
            ("instance_id", "=", self.instance.id), ("tally_guid", "=", "inv-%s" % self.alterid)])
        return self.env["account.move"].browse(mapping.odoo_res_id)

    def test_imported_invoice_keeps_the_real_quantity(self):
        move = self._invoice("3 Nos", "33.33/Nos", 100)
        self.assertEqual(move.amount_total, 100.0)
        self.assertEqual(sum(move.invoice_line_ids.filtered("product_id").mapped("quantity")), 3.0)
        move = self._invoice("", "", 500)
        self.assertEqual(move.amount_total, 500.0)
        self.assertFalse(move.invoice_line_ids.product_id, "no unit of the product is invented")

    def test_zero_quantity_is_not_sent_as_one(self):
        product = self._pull(self._closing(5))
        move = self.env["account.move"].create({
            "move_type": "out_invoice", "invoice_date": "2026-04-01",
            "partner_id": self.env["res.partner"].create({"name": "SJ Buyer"}).id,
            "invoice_line_ids": [(0, 0, {"product_id": product.id, "quantity": q, "price_unit": 10, "tax_ids": []})
                                 for q in (0, 2)]})
        move.with_context(tally_no_sync=False).action_post()
        payload = self.env["tally.sync.queue"].search([
            ("instance_id", "=", self.instance.id), ("entity", "=", "sales")]).payload
        self.assertIn("2.00", payload)
        self.assertNotIn("<ACTUALQTY>1.00", payload)

    def test_cost_centre_import(self):
        Analytic = self.env["account.analytic.account"]
        result = SyncEngine(self.env, self.instance).process_inbound_batch("cost_centre", [
            {"guid": "cc-1", "alterid": 1, "name": "SJ Centre", "parent": "Primary"}])
        self.assertEqual((result["processed"], result["errors"]), (1, 0))
        self.assertEqual(Analytic.search([("name", "=", "SJ Centre")]).company_id, self.env.company)

    def test_shared_product_stays_shared(self):
        optional, product = self.env["product.product"].create([
            {"name": "SJ Optional", "company_id": False}, {"name": "SJ Shared", "company_id": False}])
        if "optional_product_ids" in product._fields:
            other = self.env["res.company"].create({"name": "SJ Other Company"})
            optional.company_id = False
            product.optional_product_ids = optional.product_tmpl_id
            self.assertTrue(other)
        self._pull(self._closing(3), "SJ Shared")
        self.assertFalse(product.company_id)
        self.assertEqual(product.qty_available, 3.0)

    def test_service_words_are_whole_words(self):
        self.assertNotEqual(self._pull(self._closing(4), "Coffee Beans").type, "service")
        self.assertEqual(self._pull("", "Delivery Fee").type, "service")
