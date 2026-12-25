# -*- coding: utf-8 -*-
from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError


MASTER_ENTITIES = ("currency", "ledger", "uom", "stock_group", "stock_item", "godown",
                   "cost_centre", "tax")
COA_ENTITIES = ("group", "account_ledger")


class TallyOnboarding(models.TransientModel):
    """Guided first connection and initial migration from Tally.

    Three steps, in the order they must happen:

    1. **Connect** - reach Tally and confirm the company is open (direct mode),
       or prepare agent pairing (agent mode).
    2. **Options** - localisation, chart of accounts, what to bring over and
       from which date.
    3. **Run** - sets up the company, seeds the entity configuration, then pulls
       chart, masters, opening balances and vouchers in dependency order, and
       shows a summary of anything that needs attention.
    """
    _name = "tally.onboarding"
    _description = "Tally Onboarding / Initial Migration"

    state = fields.Selection(
        [("connect", "Connect"), ("options", "Options"), ("done", "Done")],
        default="connect", required=True)
    instance_id = fields.Many2one("tally.instance", ondelete="cascade")
    name = fields.Char(string="Connection Name", default=lambda s: _("Tally"))
    company_id = fields.Many2one("res.company", default=lambda s: s.env.company, required=True)
    connection_mode = fields.Selection(
        [("direct", "Direct - Odoo connects to Tally (no agent)"),
         ("agent", "On-prem agent relays")], default="direct", required=True)
    tally_host = fields.Char(string="Tally Host / IP", default="127.0.0.1")
    tally_port = fields.Integer(string="Tally Port", default=9000)
    tally_base_url = fields.Char(string="Tally Base URL")
    tally_company = fields.Char(
        string="Tally Company",
        help="Leave empty when only one company is open in Tally: it is filled in for you.")
    connection_ok = fields.Boolean(readonly=True)
    connection_message = fields.Text(readonly=True)
    tally_books_from = fields.Date(related="instance_id.tally_books_from")

    odoo_role = fields.Selection(
        [("full", "Odoo: bring vouchers and opening balances from Tally"),
         ("operational", "Tally: send invoices and payments from Odoo to Tally")],
        string="Who keeps the books?",
        help="Odoo: Tally's chart, masters, opening balances and vouchers are imported. "
             "Tally: Odoo is used for sales, purchases and stock, and Tally stays the "
             "accounting system. Vouchers and opening balances are then not imported.")
    coa_mode = fields.Selection(
        [("import", "Import CoA from Tally"),
         ("map", "Map to existing Odoo CoA")],
        string="Chart of Accounts", default="import", required=True)
    sync_coa = fields.Boolean(string="Chart of Accounts & Groups", default=True)
    sync_masters = fields.Boolean(string="Masters (parties, items, units, taxes)", default=True)
    sync_opening_balance = fields.Boolean(string="Opening Balances", default=True)
    sync_history = fields.Boolean(
        string="Vouchers from the start of the books", default=True,
        help="Recommended. Imports every voucher from 'History From' (the first day of the "
             "Tally books), so Odoo's balances tie out to Tally's at every month end. "
             "Without it only new vouchers are imported, and the opening balances will not "
             "roll forward to Tally's current balances.")
    history_from = fields.Date(string="History From")
    configure_indian_localization = fields.Boolean(
        string="Configure Indian Localization & INR", default=True,
        help="Sets company currency to INR (₹) and country to India, activates Indian GST/TDS "
             "localization and loads the Indian chart of accounts on a company with no "
             "entries yet.")
    company_state_id = fields.Many2one(
        "res.country.state", string="Company State",
        domain="[('country_id.code', '=', 'IN')]",
        default=lambda s: s.env.company.partner_id.state_id,
        help="The State of the company's GST registration. Indian GST needs it for the "
             "place of supply on every invoice.")
    tally_educational_mode = fields.Boolean(
        string="Tally Educational Mode",
        help="Only for an unlicensed TallyPrime used for testing.")
    reset_watermarks = fields.Boolean(
        string="Force Full Pull", default=True,
        help="Reset AlterID watermarks so the next pull re-exports everything.")
    run_now = fields.Boolean(
        string="Run the import now", default=True,
        help="Direct mode: pull everything immediately and show the result. Large companies "
             "can take several minutes.")
    result_html = fields.Html(readonly=True, sanitize=False)
    contact_name = fields.Char(
        string="Your Name", default=lambda s: s.env["tally.update"]._contact()["name"])
    contact_email = fields.Char(
        string="Email for Critical Bug Alerts",
        default=lambda s: s.env["tally.update"]._contact()["email"],
        help="Optional. Scidecs emails you when a fix that affects your Tally books is released, "
             "and when a new version is out. Used for nothing else.")
    contact_phone = fields.Char(
        string="Phone / WhatsApp",
        default=lambda s: s.env["tally.update"]._contact()["phone"],
        help="Optional, with country code. Only for critical bug alerts.")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        inst = self.env["tally.instance"].browse(res.get("instance_id") or [])
        if not inst:
            # One active connection per company: continue the existing one.
            inst = self._existing_instance(self.env["res.company"].browse(
                res.get("company_id") or self.env.company.id))
            if inst:
                res["instance_id"] = inst.id
        if inst.exists():
            res.update({
                "name": inst.name, "company_id": inst.company_id.id,
                "company_state_id": inst.company_id.partner_id.state_id.id,
                "connection_mode": inst.connection_mode, "tally_host": inst.tally_host,
                "tally_port": inst.tally_port, "tally_base_url": inst.tally_base_url,
                "tally_company": inst.tally_company, "coa_mode": inst.coa_mode or "import",
                "history_from": inst.history_from or inst.tally_books_from,
                "tally_educational_mode": inst.tally_educational_mode,
            })
            if inst.entity_config_ids:  # already set up once: show the answer in use
                res["odoo_role"] = inst.odoo_role
        return res

    # ------------------------------------------------------------------
    def _reopen(self):
        return {
            "type": "ir.actions.act_window", "res_model": self._name, "res_id": self.id,
            "view_mode": "form", "target": "new", "name": _("Connect to Tally"),
        }

    def _existing_instance(self, company):
        return self.env["tally.instance"].search([("company_id", "=", company.id)], limit=1)

    def _ensure_instance(self):
        vals = {
            "name": self.name or self.tally_company or _("Tally"),
            "company_id": self.company_id.id,
            "connection_mode": self.connection_mode,
            "tally_host": self.tally_host, "tally_port": self.tally_port or 9000,
            "tally_base_url": self.tally_base_url, "tally_company": self.tally_company,
        }
        if not self.instance_id:
            self.instance_id = self._existing_instance(self.company_id)
        if self.instance_id:
            self.instance_id.write(vals)
        else:
            self.instance_id = self.env["tally.instance"].create(vals)
        return self.instance_id

    def action_check_connection(self):
        """Step 1: save the endpoint, reach Tally and confirm the company."""
        self.ensure_one()
        inst = self._ensure_instance()
        if self.connection_mode == "direct":
            ok, message = inst._check_tally_company()
            vals = {"connection_ok": ok, "connection_message": message,
                    "tally_company": inst.tally_company}
            if ok:
                vals.update({"state": "options",
                             "history_from": self.history_from or inst.tally_books_from})
            self.write(vals)
        else:
            if not inst.agent_token:
                inst.action_generate_token()
            self.write({
                "connection_ok": True, "state": "options",
                "connection_message": _(
                    "Agent mode: install the Tally sync agent on the PC running TallyPrime and "
                    "pair it with this connection's token (Tally Instance > Agent tab). The "
                    "import below is queued and runs when the agent next polls."),
            })
        return self._reopen()

    def _save_alert_contact(self):
        """Keep the optional alert contact; report it shortly, outside this request."""
        update = self.env["tally.update"]
        update._validate_contact(self.contact_email, self.contact_phone)
        if not (self.contact_email or self.contact_phone):
            return
        for key in ("name", "email", "phone"):
            value = (self["contact_%s" % key] or "").strip()
            update._set("contact_" + key, value.lower() if key == "email" else value)
        update._trigger_soon()

    def action_back(self):
        self.state = "connect"
        return self._reopen()

    def _apply_entity_choices(self, inst):
        inst.action_load_default_entities()
        cfg = inst.entity_config_ids
        choices = ((COA_ENTITIES, self.sync_coa), (MASTER_ENTITIES, self.sync_masters),
                   (("opening_balance",), self.sync_opening_balance))
        for entities, wanted in choices:
            rows = cfg.filtered(lambda c, e=entities: c.entity in e)
            if not wanted:
                rows.write({"enabled": False})
            else:
                # Re-enable rows switched off earlier, except for models this
                # Odoo version does not have (account.group on Odoo 20).
                rows.filtered(lambda c: not c.enabled and (
                    not c.odoo_model_name or c.odoo_model_name in self.env)).write({"enabled": True})

    def action_start(self):
        """Step 3: set up the company and run the first import in order."""
        self.ensure_one()
        inst = self.instance_id or self._ensure_instance()
        inst._change_odoo_role(self.odoo_role or inst.odoo_role)
        books_in_tally = inst.odoo_role == "operational"
        if books_in_tally:
            self.write({"sync_opening_balance": False, "sync_history": False})
        if self.connection_mode == "direct" and not self.connection_ok:
            ok, message = inst._check_tally_company()
            if not ok:
                raise UserError(message)
        notes = []
        if self.company_state_id and inst.company_id.state_id != self.company_state_id:
            inst.company_id.write({"state_id": self.company_state_id.id})
        if self.configure_indian_localization:
            res = inst.action_setup_indian_localization()
            msg = (res.get("params") or {}).get("message") if isinstance(res, dict) else None
            if msg:
                notes.append(msg)
        history_from = self.history_from or inst.tally_books_from
        if not self.sync_history and not books_in_tally:
            history_from = fields.Date.context_today(self)
        inst.write({
            "coa_mode": self.coa_mode,
            "history_from": history_from,
            "tally_educational_mode": self.tally_educational_mode,
        })
        self._apply_entity_choices(inst)
        self._save_alert_contact()
        if self.reset_watermarks:
            inst.entity_config_ids.write({"last_alterid": 0})
        summary = _(
            "Onboarding started · CoA mode: %(coa)s · masters: %(m)s · "
            "opening balances: %(ob)s · history: %(h)s",
            coa=self.coa_mode,
            m="yes" if self.sync_masters else "no",
            ob="yes" if self.sync_opening_balance else "no",
            h=(history_from and str(history_from)) or "no",
        )
        self.env["tally.sync.log"].log(inst, "tally_to_odoo", False, "success", summary)
        inst.message_post(body=summary)

        if self.connection_mode != "direct" or not self.run_now:
            where = _("agent poll") if self.connection_mode == "agent" else _("scheduled pull")
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("Onboarding queued"),
                    "message": _("The import runs on the next %s. Watch progress in the Sync Logs.", where)
                               + (" " + self._books_in_tally_message() if books_in_tally else ""),
                    "type": "success",
                    "sticky": False,
                },
            }

        started = fields.Datetime.now()
        pulled = inst._direct_pull(include_vouchers=True)
        inst.last_pull = fields.Datetime.now()
        self.write({"state": "done",
                    "result_html": self._result_html(inst, started, pulled, notes)})
        return self._reopen()

    def _books_in_tally_message(self):
        return _("Tally keeps the books, so vouchers and opening balances were not imported from Tally. "
                 "To import them, run Connect to Tally again and choose Odoo under Who keeps the books?")

    def _not_imported(self, inst):
        """Names of the vouchers and balances the connection does not read from Tally."""
        Config = self.env["tally.entity.config"]
        labels = dict(Config._fields["entity"]._description_selection(self.env))
        names = ("opening_balance",) + tuple(inst.PULL_VOUCHER_ENTITIES)
        read = inst.entity_config_ids.filtered(
            lambda c: c.enabled and c.direction in ("tally_to_odoo", "both")).mapped("entity")
        return [labels.get(e, e) for e in names if e not in read]

    def _result_html(self, inst, started, pulled, notes):
        errors = self.env["tally.sync.log"].search_count([
            ("instance_id", "=", inst.id), ("status", "=", "error"),
            ("create_date", ">=", started)])
        quarantined = inst.quarantine_count
        counts = {}
        for m in self.env["tally.mapping"].search([("instance_id", "=", inst.id)]):
            counts[m.entity] = counts.get(m.entity, 0) + 1
        labels = dict(self.env["tally.mapping"]._fields["entity"]._description_selection(self.env))
        rows = Markup("").join(
            Markup("<tr><td>%s</td><td class='text-end'>%s</td></tr>") % (labels.get(k, k), v)
            for k, v in sorted(counts.items()))
        attention = []
        if errors:
            attention.append(_("%s errors in the Sync Logs.", errors))
        if quarantined:
            attention.append(_("%s Tally records quarantined: open Operations > Inbound "
                               "Quarantine, correct them and retry.", quarantined))
        if inst.odoo_role == "operational":
            attention.append(self._books_in_tally_message())
        else:
            skipped = self._not_imported(inst)
            if skipped:
                attention.append(_("Not imported, because it is switched off or not set to come from "
                                   "Tally under Configuration > Entity Configuration: %s.", ", ".join(skipped)))
            if not self.sync_history:
                attention.append(_("Earlier vouchers were not imported, as you chose. Odoo's balances "
                                   "will not equal Tally's."))
        if not inst.company_id.partner_id.state_id:
            attention.append(_("The company has no State: Indian GST place of supply needs it."))
        html = Markup("<p>%s</p>") % _("%(n)s records imported from '%(co)s'.",
                                       n=pulled, co=inst.tally_company)
        if attention:
            html += Markup("<div class='alert alert-warning'><b>%s</b><ul>%s</ul></div>") % (
                _("Needs attention"),
                Markup("").join(Markup("<li>%s</li>") % a for a in attention))
        else:
            html += Markup("<div class='alert alert-success'>%s</div>") % _(
                "No errors and nothing quarantined. The scheduled sync now keeps both sides "
                "up to date.")
        for n in notes:
            html += Markup("<p class='text-muted'>%s</p>") % n
        html += Markup("<table class='table table-sm'><thead><tr><th>%s</th>"
                       "<th class='text-end'>%s</th></tr></thead><tbody>%s</tbody></table>") % (
            _("Entity"), _("Linked records"), rows)
        return html

    def action_open_instance(self):
        return {"type": "ir.actions.act_window", "res_model": "tally.instance",
                "res_id": self.instance_id.id, "view_mode": "form", "target": "current"}
