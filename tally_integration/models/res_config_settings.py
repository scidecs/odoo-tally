# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    tally_default_source = fields.Selection(
        related="company_id.tally_default_source",
        readonly=False,
        string="Default Source of Truth",
        help="Which system wins on conflict by default. Tally is the accounting "
             "system, so it is authoritative unless an entity overrides this.",
    )
    tally_usage_reporting = fields.Selection(
        [("on", "On"), ("off", "Off")], default="on",
        string="Usage Reporting & Update Alerts",
        config_parameter="tally_integration.usage_reporting",
        help="Once a day the module tells Scidecs which version runs on this Odoo address and "
             "receives the latest version and critical bug notices. Off stops both.")
    tally_contact_name = fields.Char(
        string="Name", config_parameter="tally_integration.contact_name")
    tally_contact_email = fields.Char(
        string="Email", config_parameter="tally_integration.contact_email",
        help="Scidecs emails critical bug notices and new versions of this module to this "
             "address. Used for nothing else. Leave empty to not register.")
    tally_contact_phone = fields.Char(
        string="Phone / WhatsApp", config_parameter="tally_integration.contact_phone",
        help="Optional, with country code. Used only for critical bug notices.")
    tally_update_notice = fields.Html(
        string="Update Status", compute="_compute_tally_update_notice", sanitize=False)

    def _compute_tally_update_notice(self):
        notice = self.env["tally.update"]._notice_html()
        for rec in self:
            rec.tally_update_notice = notice

    def set_values(self):
        update = self.env["tally.update"]
        before = update._contact(), update._enabled()
        update._validate_contact(self.tally_contact_email, self.tally_contact_phone)
        super().set_values()
        if (update._contact(), update._enabled()) != before and update._enabled():
            update._trigger_soon()
