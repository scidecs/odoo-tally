# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    tally_default_source = fields.Selection(
        [("tally", "Tally"), ("odoo", "Odoo")],
        string="Default Source of Truth",
        default="tally",
        help="Which system wins on conflict by default. Tally is the accounting "
             "system, so it is authoritative unless an entity overrides this.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        # The company's own contact is created here: it is not a trading party
        # and must not be queued for Tally as a party ledger.
        return super(ResCompany, self.with_context(tally_no_sync=True)).create(vals_list) \
            .with_context(self.env.context)
