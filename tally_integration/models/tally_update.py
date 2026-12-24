# -*- coding: utf-8 -*-
"""Usage reporting and update alerts.

Once a day, and right after install, upgrade or a change of the alert contact, the module
tells Scidecs which version runs where, and gets back the latest version and the bug notices
that apply to the installed one. Those are shown on the Tally connection and in Settings, and
a critical notice is posted once to each connection's chatter so its followers are told. Each
administrator also gets one to-do per new version, removed after the upgrade.

What is sent: an anonymous install ID (a hash of the database UUID), the Odoo address
(``web.base.url``), the names of the Odoo companies and the main company's country, the name of
the Tally company each connection is linked to, Odoo and module versions and edition, the number
of companies and internal users, per connection its mode, state and record counts, and the
contact name, email and phone only when someone entered them for alerts. A renamed Odoo or Tally
company is reported within the hour.
Never sent: accounting, customer, product or stock data, Tally addresses or credentials.

Settings > Tally Prime > Updates & Critical Alerts turns it off. A failed request never affects
synchronisation; it is tried again an hour later.
"""
import hashlib
import ipaddress
import json
import logging
import re
import urllib.request
from datetime import timedelta
from urllib.parse import urlsplit

from markupsafe import Markup, escape

from odoo import _, api, fields, models, release
from odoo.tools import config

from .compat import config_param, set_config_param

_logger = logging.getLogger(__name__)

ENDPOINT = "https://odootally-telemetry.vikram-dfa.workers.dev/v1/ping"
MODULE = "tally_integration"
P = MODULE + "."
HEARTBEAT = timedelta(hours=23)
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def classify_url(url):
    """Kind of address Odoo runs on: localhost, private-network, odoo.sh, odoo.com or custom-domain."""
    host = (urlsplit(url or "").hostname or "").lower().rstrip(".")
    if not host:
        return "unknown"
    if host in ("localhost", "0.0.0.0") or host.endswith(".localhost"):
        return "localhost"
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_loopback:
            return "localhost"
        return "private-network" if (ip.is_private or ip.is_link_local) else "custom-domain"
    except ValueError:
        pass
    if host.endswith(".odoo.sh"):
        return "odoo.sh"
    if host.endswith(".odoo.com"):
        return "odoo.com"
    if "." not in host or host.endswith((".local", ".lan", ".internal", ".home", ".corp")):
        return "private-network"
    return "custom-domain"


def version_tuple(version):
    """'19.0.1.3.3' or '1.3.3' -> (1, 3, 3)."""
    parts = []
    for piece in str(version or "").split("."):
        try:
            parts.append(int(piece))
        except ValueError:
            parts.append(0)
    tail = parts[2:] if len(parts) >= 5 else parts
    return tuple((tail + [0, 0, 0])[:3])


def safe_https(url):
    url = str(url or "")
    return url if url.startswith("https://") and len(url) < 500 else ""


class TallyUpdate(models.AbstractModel):
    _name = "tally.update"
    _description = "Tally: usage reporting and update alerts"

    # ------------------------------------------------------------------ state
    @api.model
    def _param(self, key, default=False):
        return config_param(self.env, P + key, default)

    @api.model
    def _set(self, key, value):
        set_config_param(self.env, P + key, value)

    @api.model
    def _enabled(self):
        return self._param("usage_reporting", "on") != "off"

    @api.model
    def _module_version(self):
        module = self.env["ir.module.module"].sudo().search([("name", "=", "tally_integration")], limit=1)
        return module.latest_version or ""

    @api.model
    def _contact(self):
        return {
            "name": (self._param("contact_name") or "").strip(),
            "email": (self._param("contact_email") or "").strip().lower(),
            "phone": (self._param("contact_phone") or "").strip(),
        }

    @api.model
    def _contact_hash(self, contact):
        return hashlib.sha256(json.dumps(contact, sort_keys=True).encode()).hexdigest()[:16]

    @api.model
    def _identity(self):
        """Names that identify the business; a change is reported within the hour."""
        companies = self.env["res.company"].sudo().search([], order="id")
        instances = self.env["tally.instance"].sudo().with_context(active_test=False).search([], order="id")
        tally = []
        for name in instances.mapped("tally_company"):
            name = (name or "").strip()
            if name and name not in tally:
                tally.append(name)
        return {
            "company_name": companies[:1].name or "",
            "company_names": companies.mapped("name"),
            "tally_companies": tally,
        }

    # ------------------------------------------------------------------ payload
    @api.model
    def _payload(self, event):
        env = self.env
        uuid = config_param(env, "database.uuid") or env.cr.dbname
        main = env["res.company"].sudo().search([], order="id", limit=1)
        base_url = config_param(env, "web.base.url") or ""
        identity = self._identity()
        instances = []
        for inst in env["tally.instance"].sudo().with_context(active_test=False).search([]):
            instances.append({
                "company": inst.company_id.name,
                "tally_company": inst.tally_company or None,
                "mode": inst.connection_mode,
                "state": inst.state,
                "active": inst.active,
                "inventory": inst.tally_inventory,
                "educational": bool(inst.tally_educational_mode),
                "onboarded": bool(inst.onboarding_done),
                "last_pull": inst.last_pull and fields.Datetime.to_string(inst.last_pull)[:10] or None,
                "mappings": inst.mapping_count,
                "queue_failed": inst.queue_failed,
                "quarantined": inst.quarantine_count,
                "synced_today": inst.synced_today,
            })
        users = env["res.users"].sudo().search_count([("share", "=", False), ("active", "=", True)])
        return {
            "schema": 1,
            "event": event,
            "install_id": hashlib.sha256(str(uuid).encode()).hexdigest(),
            "base_url": base_url[:300],
            "url_type": classify_url(base_url),
            "company_name": main.name,
            "company_names": identity["company_names"],
            "tally_companies": identity["tally_companies"],
            "country": main.country_id.code or None,
            "odoo_version": release.version,
            "odoo_edition": env["tally.instance"]._is_enterprise() and "enterprise" or "community",
            "module_version": self._module_version(),
            "companies": env["res.company"].sudo().search_count([]),
            "users": users,
            "neutralized": bool(config_param(env, "database.is_neutralized")),
            "instances": instances,
            "contact": self._contact(),
        }

    # ------------------------------------------------------------------ sending
    @api.model
    def _post(self, payload):
        """POST the payload; return the decoded answer or None. Never raises."""
        url = self._param("usage_endpoint") or ENDPOINT
        request = urllib.request.Request(
            url, data=json.dumps(payload).encode(), method="POST",
            headers={"Content-Type": "application/json",
                     "User-Agent": "odoo-tally/%s" % payload.get("module_version", "")})
        try:
            with urllib.request.urlopen(request, timeout=8) as response:
                return json.loads(response.read(65536).decode() or "{}")
        except Exception as err:  # network down, proxy, DNS: try again next hour
            _logger.info("Tally update check not reached (%s); retrying later.", err)
            return None

    @api.model
    def _due_event(self):
        """Which event to send now, or None."""
        last_sent = self._param("usage_last_sent")
        if not last_sent:
            return "install"
        if self._param("usage_last_version") != self._module_version():
            return "upgrade"
        if self._param("usage_contact_hash") != self._contact_hash(self._contact()):
            return "register"
        if self._param("usage_identity_hash") != self._contact_hash(self._identity()):
            return "rename"
        try:
            last = fields.Datetime.to_datetime(last_sent)
        except Exception:
            return "heartbeat"
        if not last or fields.Datetime.now() - last >= HEARTBEAT:
            return "heartbeat"
        return None

    @api.model
    def _report(self, force=None):
        """Send one report if one is due (or ``force`` names the event). Returns the answer."""
        if not self._enabled() or config.get("test_enable") and not self.env.context.get("tally_update_test"):
            return None
        event = force or self._due_event()
        if not event:
            return None
        payload = self._payload(event)
        answer = self._post(payload)
        if not isinstance(answer, dict) or not answer.get("ok"):
            return None
        self._set("usage_last_sent", fields.Datetime.to_string(fields.Datetime.now()))
        self._set("usage_last_version", payload["module_version"])
        self._set("usage_contact_hash", self._contact_hash(payload["contact"]))
        self._set("usage_identity_hash", self._contact_hash(self._identity()))
        self._store_answer(answer)
        return answer

    @api.model
    def _store_answer(self, answer):
        advisories = []
        for adv in (answer.get("advisories") or [])[:20]:
            if not isinstance(adv, dict) or not adv.get("id"):
                continue
            advisories.append({
                "id": str(adv["id"])[:40],
                "severity": "critical" if adv.get("severity") == "critical" else "important",
                "title": str(adv.get("title") or "")[:200],
                "detail": str(adv.get("detail") or "")[:1000],
                "fixed_in": str(adv.get("fixed_in") or "")[:20],
                "url": safe_https(adv.get("url")),
            })
        self._set("update_latest", str(answer.get("latest") or "")[:20])
        self._set("update_note", str(answer.get("latest_note") or "")[:300])
        self._set("update_url", safe_https(answer.get("download_url")))
        self._set("update_advisories", json.dumps(advisories))
        self._announce(advisories)

    @api.model
    def _announce(self, advisories):
        """Post each new critical notice once on every active connection's chatter."""
        posted = set(filter(None, (self._param("update_announced") or "").split(",")))
        new = [a for a in advisories if a["severity"] == "critical" and a["id"] not in posted]
        if not new:
            return
        instances = self.env["tally.instance"].sudo().search([])
        for adv in new:
            body = Markup("<p><b>%s</b> %s</p><p>%s</p><p>%s</p>") % (
                _("Critical fix available:"), adv["title"], adv["detail"],
                _("Fixed in version %s. Update the Odoo Tally Integration module.") % adv["fixed_in"])
            for inst in instances:
                inst.message_post(body=body, subtype_xmlid="mail.mt_comment")
            posted.add(adv["id"])
        self._set("update_announced", ",".join(sorted(posted)))

    @api.model
    def _cron_report(self):
        self._report()
        try:
            with self.env.cr.savepoint():
                self._sync_update_todos()
        except Exception:  # a reminder must never stop the update check
            _logger.exception("%s update reminder could not be prepared", MODULE)

    @api.model
    def _trigger_soon(self):
        """Report shortly after a change, outside the user's request."""
        cron = self.env.ref("tally_integration.cron_tally_update_check", raise_if_not_found=False)
        if cron:
            cron.sudo()._trigger()

    # ------------------------------------------------------------------ display
    @api.model
    def _update_status(self):
        """What is waiting for this database, or ``None`` when it is up to date or reporting is off."""
        if not self._enabled():
            return None
        installed = self._module_version()
        latest = self._param("update_latest") or ""
        try:
            advisories = json.loads(self._param("update_advisories") or "[]")
        except ValueError:
            advisories = []
        current = version_tuple(installed)
        open_ = [a for a in advisories if version_tuple(a.get("fixed_in")) > current]
        newer = latest and version_tuple(latest) > current
        if not open_ and not newer:
            return None
        url = (self._param("update_url") or "").replace("{serie}", release.serie)
        candidates = [a.get("fixed_in") for a in open_] + ([latest] if newer else [])
        return {
            "installed": installed,
            "latest": latest,
            "advisories": open_,
            "critical": any(a.get("severity") == "critical" for a in open_),
            "url": url,
            "target": ".".join(str(n) for n in max(version_tuple(v) for v in candidates)),
        }

    @api.model
    def _sync_update_todos(self):
        """Ask every administrator once per new version to upgrade; clear the to-dos once it is done."""
        status = self._update_status()
        try:
            ids = [int(i) for i in json.loads(self._param("update_todo_ids") or "[]")]
        except (TypeError, ValueError):
            ids = []
        if status and self._param("update_todo_version") == status["target"]:
            return
        if not status and not ids:
            return
        # Only to-dos this app created: their ids are kept in a system parameter.
        self.env["mail.activity"].sudo().browse(ids).exists().filtered(
            lambda a: a.res_model == "res.partner" and MODULE in (a.note or "")).unlink()
        created = []
        if status:
            admins = self.env["res.users"].sudo().search([("share", "=", False)]).filtered(
                lambda user: user.has_group("base.group_system"))
            partner = self.env["res.company"].sudo().search([], order="id", limit=1).partner_id
            for user in admins[:20]:
                created += partner.with_context(mail_activity_quick_update=True).activity_schedule(
                    "mail.mail_activity_data_todo",
                    # Due today: Odoo shows no number on the activity icon for later dates.
                    date_deadline=fields.Date.context_today(self),
                    summary=_("Update Odoo Tally Integration to %s", status["target"]),
                    note=self._todo_note(status),
                    user_id=user.id,
                ).ids
        self._set("update_todo_ids", json.dumps(created))
        self._set("update_todo_version", status["target"] if status else "")

    @api.model
    def _todo_note(self, status):
        parts = [Markup("<p>%s</p>") % _(
            "This database runs version %(installed)s of Odoo Tally Integration. Version %(target)s is available.",
            installed=status["installed"], target=status["target"])]
        fixes = [a.get("title") for a in status["advisories"]] or [self._param("update_note")]
        fixes = [fix for fix in fixes if fix]
        if fixes:
            parts.append(Markup("<p>%s</p><ul>%s</ul>") % (
                _("It fixes:"), Markup("").join(Markup("<li>%s</li>") % fix for fix in fixes)))
        steps = []
        if status["url"]:
            steps.append(Markup("<a href='%s' target='_blank' rel='noopener'>%s</a>") % (
                status["url"], _("Download the update")))
        steps += [
            _("Replace the folder %s in your addons folder with the new one.", MODULE),
            _("Restart Odoo."),
            _("Open Apps, find Odoo Tally Integration and choose Upgrade."),
        ]
        parts.append(Markup("<ol>%s</ol>") % Markup("").join(Markup("<li>%s</li>") % step for step in steps))
        return Markup("").join(parts)

    @api.model
    def _notice_html(self):
        """Banner for the connection form and Settings; empty when up to date."""
        status = self._update_status()
        if not status:
            return False
        installed, latest, url = status["installed"], status["latest"], status["url"]
        open_, critical = status["advisories"], status["critical"]
        parts = []
        if open_:
            parts.append(Markup("<b>%s</b>") % (
                _("Critical bug fixes are waiting for this database.") if critical
                else _("Important fixes are waiting for this database.")))
            items = Markup("").join(
                Markup("<li><b>%s</b> (%s %s)%s</li>") % (
                    a.get("title"), _("fixed in"), a.get("fixed_in"),
                    Markup(" <a href='%s' target='_blank' rel='noopener'>%s</a>") % (a["url"], _("details"))
                    if a.get("url") else "")
                for a in open_)
            parts.append(Markup("<ul class='mb-1'>%s</ul>") % items)
        version_line = _("Installed: %(installed)s. Latest: %(latest)s.", installed=installed, latest=latest or "-")
        parts.append(Markup("<div>%s %s</div>") % (version_line, self._param("update_note") or ""))
        if url:
            parts.append(Markup("<div><a href='%s' target='_blank' rel='noopener'>%s</a> %s</div>") % (
                url, _("Download the update"), _("then replace the app folder, restart Odoo and upgrade the module in Apps.")))
        css = "alert-danger" if critical else "alert-warning"
        return Markup("<div class='alert %s mb-0' role='alert'>%s</div>") % (css, Markup("").join(parts))

    @api.model
    def _validate_contact(self, email, phone):
        from odoo.exceptions import UserError
        if email and not EMAIL_RE.match(email.strip()):
            raise UserError(_("Enter a valid email address for update alerts."))
        if phone and len(re.sub(r"\D", "", phone)) < 7:
            raise UserError(_("Enter a valid phone number for update alerts, with country code."))
