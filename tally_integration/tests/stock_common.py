# -*- coding: utf-8 -*-
from odoo.tests import TransactionCase

from ..models.compat import move_uom_field
from ..services.sync_engine import SyncEngine
from ..services.tally_xml_parser import parse_stock_items_from_xml, parse_tally_xml_root


class TallyStockCase(TransactionCase):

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

    def _sync(self, body, name="Stock Test Valve"):
        """A sync in which the item itself was not edited in Tally (same AlterID)."""
        xml = ('<ENVELOPE><STOCKITEM NAME="%s"><GUID>guid-%s</GUID><ALTERID> %s</ALTERID>'
               '<BASEUNITS>Nos</BASEUNITS>%s</STOCKITEM></ENVELOPE>') % (name, name, self.alterid, body)
        engine = SyncEngine(self.env, self.instance)
        self.instance._process_pull_step(engine, "stock_item", xml, [], [], {})
        self.env.invalidate_all()
