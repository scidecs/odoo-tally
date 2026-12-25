# -*- coding: utf-8 -*-
"""After an install or upgrade from Apps, an administrator is asked once for an alert contact.

*Skip* sends no contact details and the question does not come back. It is not asked when a contact
is known, when usage reporting is off, or when another Scidecs app on this database already asked.
"""
from odoo import _, api, fields, models, release
from odoo.exceptions import UserError

from .compat import config_param, set_config_param
from .tally_update import MODULE

ASKED = "scidecs.contact_asked"  # shared by all Scidecs apps: one question per database


class TallyWelcome(models.TransientModel):
    _name = "tally.welcome"
    _description = "Tally: alert contact"

    contact_name = fields.Char(string="Name")
    contact_email = fields.Char(string="Email")
    contact_phone = fields.Char(string="Phone / WhatsApp")

    def _compute_display_name(self):
        for rec in self:
            rec.display_name = _("Alert contact")

    @api.model
    def _welcome_action(self):
        """Opened once by Odoo after an install or upgrade from Apps (see ``ir.actions.todo``)."""
        update = self.env["tally.update"]
        contact = update._contact()
        if (not self.env.user.has_group("base.group_system") or not update._enabled()
                or contact["email"] or contact["phone"] or config_param(self.env, ASKED)):
            return self.env["ir.module.module"].next()
        set_config_param(self.env, ASKED, MODULE)
        # A page, not a pop-up: Odoo reloads first, so the new menus are there however it is left.
        path = "/odoo/action-%s" if release.version_info[0] >= 18 else "/web#action=%s"
        return {"type": "ir.actions.act_url", "target": "self", "url": path % (MODULE + ".action_scidecs_welcome")}

    def action_welcome_save(self):
        self.ensure_one()
        values = {key: (self["contact_" + key] or "").strip() for key in ("name", "email", "phone")}
        if not values["email"] and not values["phone"]:
            raise UserError(_("Enter an email or a phone number, or choose Skip."))
        update = self.env["tally.update"]
        update._validate_contact(values["email"], values["phone"])
        values["email"] = values["email"].lower()
        for key, value in values.items():
            update._set("contact_" + key, value)
        update._trigger_soon()
        return self.action_welcome_skip()

    def action_welcome_skip(self):
        """Go where Odoo goes after an install; this also loads the new menus."""
        return self.env["ir.module.module"].next()
