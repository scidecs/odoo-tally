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

    def _sync(self, body, name="Stock Test Valve"):
        """A sync in which the item itself was not edited in Tally (same AlterID)."""
        xml = ('<ENVELOPE><STOCKITEM NAME="%s"><GUID>guid-%s</GUID><ALTERID> %s</ALTERID>'
               '<BASEUNITS>Nos</BASEUNITS>%s</STOCKITEM></ENVELOPE>') % (name, name, self.alterid, body)
        engine = SyncEngine(self.env, self.instance)
        self.instance._process_pull_step(engine, "stock_item", xml, [], [], {})
        self.env.invalidate_all()

    def test_stock_moved_by_a_tally_voucher_is_followed(self):
        product = self._pull(self._closing(20))
        self._sync(self._closing(12) + '<CLOSINGVALUE TYPE="Amount">-1500.00</CLOSINGVALUE>')
        self.assertEqual(product.qty_available, 12.0)
        self.assertEqual(product.standard_price, 125.0)
        self.assertEqual(self.instance.tally_closing_stock_value, 1500.0)
        self._sync(NIL)
        self.assertEqual(product.qty_available, 0.0)
        self._sync(self._closing(4))
        self.assertEqual(product.qty_available, 4.0)
        self._sync("")
        self.assertEqual(product.qty_available, 4.0)

    def test_tally_voucher_does_not_overwrite_stock_kept_in_odoo(self):
        product = self._pull(self._closing(20))
        self._deliver(product, 4)
        before = len(self._warnings())
        for _sync in range(3):
            self._sync(self._closing(12))
        self.assertEqual(product.qty_available, 16.0)
        self.assertEqual(len(self._warnings()), before + 1, "a difference is reported once")
        self._sync(self._closing(11))
        self.assertEqual(len(self._warnings()), before + 2, "a new difference is reported")
        self._sync(self._closing(16))
        self._sync(self._closing(11))
        self.assertEqual(len(self._warnings()), before + 3, "a difference that returns is reported")

    def test_unchanged_stock_creates_no_moves(self):
        product = self._pull(self._closing(20))
        domain = [("product_id", "=", product.id)]
        before = self.env["stock.move"].search_count(domain)
        self._sync(self._closing(20))
        self.assertEqual(self.env["stock.move"].search_count(domain), before)

    def test_stock_follows_the_configured_direction(self):
        product = self._pull(self._closing(20))
        config = self.instance.entity_config_ids.filtered(lambda c: c.entity == "stock_item")
        config.source_of_truth = "odoo"
        self._sync(self._closing(5))
        self.assertEqual(product.qty_available, 20.0)
        config.write({"source_of_truth": "bidirectional", "direction": "odoo_to_tally"})
        self._sync(self._closing(5))
        self.assertEqual(product.qty_available, 20.0)

    def test_stock_items_are_always_read_in_full(self):
        """Vouchers move stock without a new AlterID, whatever the delta option."""
        self.env["tally.entity.config"].create({
            "instance_id": self.instance.id, "entity": "uom", "enabled": True,
            "direction": "both", "source_of_truth": "bidirectional"})
        self.instance.use_tdl_delta = True
        self.instance.entity_config_ids.write({"last_alterid": 50})
        plan = dict(self.instance._pull_plan(include_vouchers=False))
        self.assertIn("$AlterID", plan["uom"])
        self.assertNotIn("$AlterID", plan["stock_item"])

    def test_product_brings_its_missing_stock_groups_and_unit(self):
        Category = self.env["product.category"]
        parent = Category.create({"name": "Unsent Parent"})
        child = Category.create({"name": "Unsent Child", "parent_id": parent.id})
        linked = Category.create({"name": "Already In Tally"})
        for entity in ("stock_group", "uom"):
            self.env["tally.entity.config"].create({
                "instance_id": self.instance.id, "entity": entity, "enabled": True,
                "direction": "both", "source_of_truth": "bidirectional"})
        unit = self.env.ref("uom.product_uom_unit")
        for entity, record in (("stock_group", linked), ("uom", unit)):
            self.env["tally.mapping"].create({
                "instance_id": self.instance.id, "entity": entity, "last_origin": "tally",
                "tally_guid": "linked-" + entity, "tally_name": record.name,
                "odoo_model_name": record._name, "odoo_res_id": record.id})
        Product = self.env["product.template"].with_context(tally_no_sync=False)
        Product.create([{"name": "In Unsent", "categ_id": child.id},
                        {"name": "In Linked", "categ_id": linked.id}])
        queue = self.env["tally.sync.queue"].search([("instance_id", "=", self.instance.id)], order="id")
        groups = queue.filtered(lambda q: q.entity == "stock_group")
        self.assertEqual(groups.mapped("odoo_res_id"), [parent.id, child.id])
        self.assertFalse(queue.filtered(lambda q: q.entity == "uom"), "a unit Tally already has is not sent")
        self.assertEqual(len(queue.filtered(lambda q: q.entity == "stock_item")), 2)
