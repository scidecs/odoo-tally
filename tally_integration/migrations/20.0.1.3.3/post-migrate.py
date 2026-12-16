# -*- coding: utf-8 -*-
"""1.3.3: name the transfers that earlier versions synchronised backwards.

Until 1.3.2 the two sides of a Tally Stock Journal were read and written the
wrong way round: a transfer from godown A to B arrived as B to A. Totals were
right, the split over godowns was not. Done transfers are not changed here; they
are listed in the sync log so that the godown quantities can be checked.
"""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    for instance in env["tally.instance"].with_context(active_test=False).search([]):
        mappings = env["tally.mapping"].search([
            ("instance_id", "=", instance.id), ("entity", "=", "stock_journal"),
            ("odoo_model_name", "=", "stock.picking")])
        for origin, where in (("tally", "Odoo"), ("odoo", "Tally")):
            pickings = env["stock.picking"].browse(
                mappings.filtered(lambda m: m.last_origin == origin).mapped("odoo_res_id")).exists()
            pickings = pickings.filtered(lambda p: p.state == "done" and any(
                m.location_id != m.location_dest_id for m in p.move_ids))
            if pickings:
                env["tally.sync.log"].log(
                    instance, "tally_to_odoo" if origin == "tally" else "odoo_to_tally",
                    "stock_journal", "warning",
                    "Version 1.3.2 and earlier booked the source and destination godowns of these transfers "
                    "the wrong way round in %s. Totals are right; check the quantity per godown: %s" % (
                        where, ", ".join(pickings.mapped("name"))))
