# -*- coding: utf-8 -*-
"""Tally's stock figures must never wipe stock that was changed in Odoo."""
from odoo.tests import TransactionCase, tagged

from ..models.compat import move_uom_field
from ..services.sync_engine import SyncEngine
from ..services.tally_xml_parser import parse_stock_items_from_xml, parse_tally_xml_root

# Formats as exported by TallyPrime: a nil balance is an empty tag.
NIL = '<CLOSINGBALANCE TYPE="Quantity"></CLOSINGBALANCE>'


@tagged("post_install", "-at_install")
class TestTallyStockProtection(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tally_no_sync=True))
        cls.env["tally.instance"].search([("active", "=", True)]).write({"active": False})
        cls.instance = cls.env["tally.instance"].create({
            "odoo_role": "full",
            "name": "Stock Test Tally", "company_id": cls.env.company.id,
            "tally_company": "Stock Co", "direct_auto_pull": False,
        })
        cls.env["tally.entity.config"].create({
            "instance_id": cls.instance.id, "entity": "stock_item", "enabled": True,
            "direction": "both", "source_of_truth": "bidirectional",
        })
        cls.warehouse = cls.env["stock.warehouse"].search([("company_id", "=", cls.env.company.id)], limit=1)
        cls.stock = cls.warehouse.lot_stock_id
        cls.alterid = 100

    def _closing(self, qty):
        return '<CLOSINGBALANCE TYPE="Quantity"> %s Nos</CLOSINGBALANCE>' % qty

    def _pull(self, body, name="Stock Test Valve"):
        """A fresh sync of one item, through the parser and the engine."""
        type(self).alterid += 1
        xml = ('<ENVELOPE><STOCKITEM NAME="%s"><GUID>guid-%s</GUID><ALTERID> %s</ALTERID>'
               '<BASEUNITS>Nos</BASEUNITS>%s</STOCKITEM></ENVELOPE>') % (name, name, self.alterid, body)
        result = SyncEngine(self.env, self.instance).process_inbound_batch(
            "stock_item", parse_stock_items_from_xml(parse_tally_xml_root(xml)))
        self.assertEqual((result["processed"], result["errors"]), (1, 0))
        self.env.invalidate_all()
        return self.env["product.product"].search([("name", "=", name)])

    def _move(self, product, qty, operation, source, destination):
        vals = {"product_id": product.id, "product_uom_qty": qty, "location_id": source.id,
                "location_dest_id": destination.id, move_uom_field(self.env): product.uom_id.id}
        if "name" in self.env["stock.move"]._fields:
            vals["name"] = product.name
        picking = self.env["stock.picking"].create({
            "picking_type_id": operation.id, "location_id": source.id,
            "location_dest_id": destination.id, "move_ids": [(0, 0, vals)]})
        picking.action_confirm()
        picking.move_ids.quantity = qty
        picking.move_ids.picked = True
        picking.button_validate()
        self.assertEqual(picking.state, "done")

    def _receive(self, product, qty):
        self._move(product, qty, self.warehouse.in_type_id,
                   self.env.ref("stock.stock_location_suppliers"), self.stock)

    def _deliver(self, product, qty):
        self._move(product, qty, self.warehouse.out_type_id,
                   self.stock, self.env.ref("stock.stock_location_customers"))

    def _count(self, product, qty):
        self.env["stock.quant"].with_context(inventory_mode=True).create({
            "product_id": product.id, "location_id": self.stock.id, "inventory_quantity": qty,
        }).action_apply_inventory()
        self.env.invalidate_all()

    def _warnings(self):
        return self.env["tally.sync.log"].search([
            ("instance_id", "=", self.instance.id), ("entity", "=", "stock_item"), ("status", "=", "warning")])

    def test_odoo_purchases_and_sales_survive_every_tally_quantity(self):
        """Import masters, buy and sell in Odoo, sync again: stock stays."""
        bodies = {
            "missing": "", "nil": NIL, "self-closed": "<CLOSINGBALANCE/>", "zero": self._closing(0),
            "opening only": "<OPENINGBALANCE> 5 Nos</OPENINGBALANCE>", "outdated": self._closing(3),
        }
        for name, body in bodies.items():
            with self.subTest(tally_quantity=name):
                product = self._pull("", name="Item " + name)
                self._receive(product, 10)
                self._deliver(product, 3)
                before = len(self._warnings())
                self._pull(body, name="Item " + name)
                self.assertEqual(product.qty_available, 7.0)
                self.assertEqual(len(self._warnings()), before + 1)

    def test_opening_stock_from_tally_plus_odoo_sales_survives(self):
        product = self._pull(self._closing(20))
        self.assertEqual(product.qty_available, 20.0)
        self._deliver(product, 4)
        self._pull(self._closing(20))
        self.assertEqual(product.qty_available, 16.0)

    def test_matching_quantity_raises_no_warning(self):
        product = self._pull("")
        self._receive(product, 10)
        before = len(self._warnings())
        self._pull(self._closing(10))
        self.assertEqual(product.qty_available, 10.0)
        self.assertEqual(len(self._warnings()), before)

    def test_count_made_in_odoo_survives(self):
        product = self._pull(self._closing(20))
        self._count(product, 18)
        self._pull(self._closing(20))
        self.assertEqual(product.qty_available, 18.0)

    def test_existing_odoo_stock_survives_the_first_import(self):
        product = self.env["product.product"].create({"name": "Already In Odoo", "is_storable": True})
        self._count(product, 12)
        self.assertEqual(self._pull(NIL, name="Already In Odoo"), product)
        self.assertEqual(product.qty_available, 12.0)

    def test_stock_kept_in_tally_still_follows_tally(self):
        """Including an item sold out in Tally, and after a transfer in Odoo."""
        product = self._pull(self._closing(20))
        self._pull(self._closing(8))
        self.assertEqual(product.qty_available, 8.0)
        shelf = self.env["stock.location"].create({
            "name": "Shelf", "location_id": self.stock.id, "usage": "internal"})
        self._move(product, 2, self.warehouse.int_type_id, self.stock, shelf)
        self._pull(self._closing(6))
        self.assertEqual(product.qty_available, 6.0)
        self._pull(NIL)
        self.assertEqual(product.qty_available, 0.0)
        self._pull(self._closing(5))
        self.assertEqual(product.qty_available, 5.0)

    def test_missing_quantity_keeps_stock_that_came_from_tally(self):
        product = self._pull(self._closing(20))
        self._pull("")
        self.assertEqual(product.qty_available, 20.0)
