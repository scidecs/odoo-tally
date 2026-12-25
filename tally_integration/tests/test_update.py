# -*- coding: utf-8 -*-
"""Usage reporting and update alerts: what is sent, when, and what the user sees."""
import json
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

from ..models.compat import config_param, set_config_param
from ..models.tally_update import MODULE, classify_url, version_tuple
from ..models.tally_welcome import ASKED

ANSWER = {
    "ok": True, "latest": "9.9.9", "latest_note": "Newer.",
    "download_url": "https://apps.odoo.com/apps/modules/{serie}/tally_integration",
    "advisories": [
        {"id": "OT-T-1", "severity": "critical", "title": "Old bug", "detail": "Detail.",
         "fixed_in": "9.9.0", "url": "https://example.com/a"},
        {"id": "OT-T-2", "severity": "critical", "title": "Fixed long ago", "detail": "",
         "fixed_in": "0.0.1", "url": "javascript:alert(1)"},
    ],
}


@tagged("post_install", "-at_install")
class TestTallyUpdate(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.update = cls.env["tally.update"].with_context(tally_update_test=True)
        cls.instance = cls.env["tally.instance"].search(
            [("company_id", "=", cls.env.company.id)], limit=1) or cls.env["tally.instance"].create(
            {"name": "Update Test"})

    def setUp(self):
        super().setUp()
        # Start from a database that has never reported.
        for key in ("usage_reporting", "usage_last_sent", "usage_last_version", "usage_contact_hash",
                    "usage_identity_hash",
                    "update_latest", "update_note", "update_url", "update_advisories",
                    "update_announced", "update_todo_ids", "update_todo_version", "contact_name", "contact_email", "contact_phone"):
            self.update._set(key, False)

    def _post(self, answer=ANSWER):
        sent = []

        def fake(_self, payload):
            sent.append(payload)
            return answer
        return sent, patch.object(type(self.env["tally.update"]), "_post", fake)

    def test_classify_url(self):
        cases = {
            "http://localhost:8069": "localhost", "http://127.0.0.1:8069": "localhost",
            "http://[::1]:8069": "localhost", "http://odoo.localhost": "localhost",
            "http://192.168.1.20:8069": "private-network", "http://10.0.0.5": "private-network",
            "http://erp-server:8069": "private-network", "http://odoo.lan": "private-network",
            "https://acme.odoo.sh": "odoo.sh", "https://acme.odoo.com": "odoo.com",
            "https://erp.acme.in": "custom-domain", "http://49.36.10.2:8069": "custom-domain",
            "": "unknown",
        }
        for url, kind in cases.items():
            self.assertEqual(classify_url(url), kind, url)

    def test_version_tuple(self):
        self.assertEqual(version_tuple("19.0.1.3.3"), (1, 3, 3))
        self.assertEqual(version_tuple("1.3.4"), (1, 3, 4))
        self.assertLess(version_tuple("20.0.1.3.3"), version_tuple("1.3.10"))

    def test_payload_contents(self):
        self.update._set("contact_email", "ops@acme.in")
        payload = self.update._payload("heartbeat")
        self.assertEqual(len(payload["install_id"]), 64)
        self.assertEqual(payload["base_url"], config_param(self.env, "web.base.url") or "")
        self.assertEqual(payload["module_version"], self.update._module_version())
        self.assertEqual(payload["contact"]["email"], "ops@acme.in")
        inst = [i for i in payload["instances"] if i["mode"] == self.instance.connection_mode]
        self.assertTrue(inst)
        # Nothing about where Tally is or how to log in to it.
        text = json.dumps(payload)
        for secret in ("tally_host", "auth_password", "agent_token", "127.0.0.1:9000"):
            self.assertNotIn(secret, text)

    def test_schedule_install_heartbeat_upgrade_register(self):
        sent, fake = self._post()
        with fake:
            self.assertEqual(self.update._report()["latest"], "9.9.9")
            self.assertIsNone(self.update._report(), "nothing due straight after a report")
            self.update._set("usage_last_sent", fields.Datetime.to_string(
                fields.Datetime.now() - timedelta(hours=24)))
            self.update._report()
            self.update._set("usage_last_version", "19.0.1.0.0")
            self.update._report()
            self.update._set("contact_phone", "+91 98765 43210")
            self.update._report()
        self.assertEqual([p["event"] for p in sent], ["install", "heartbeat", "upgrade", "register"])

    def test_off_sends_nothing_and_hides_notice(self):
        sent, fake = self._post()
        with fake:
            self.update._report()
            self.update._set("usage_reporting", "off")
            self.update._set("usage_last_sent", False)
            self.assertIsNone(self.update._report())
        self.assertEqual(len(sent), 1)
        self.assertFalse(self.update._notice_html())

    def test_no_network_in_tests_without_opt_in(self):
        sent, fake = self._post()
        with fake:
            self.assertIsNone(self.env["tally.update"]._report())
        self.assertFalse(sent)

    def test_failed_request_changes_nothing(self):
        sent, fake = self._post(answer=None)
        with fake:
            self.assertIsNone(self.update._report())
            self.assertEqual(self.update._due_event(), "install")

    def test_notice_lists_open_fixes_only(self):
        sent, fake = self._post()
        with fake:
            self.update._report()
        notice = str(self.instance.update_notice)
        self.assertIn("alert-danger", notice)
        self.assertIn("Old bug", notice)
        self.assertNotIn("Fixed long ago", notice)
        self.assertNotIn("javascript:", notice)
        self.assertIn("/apps/modules/", notice)
        self.assertNotIn("{serie}", notice)

    def test_up_to_date_shows_nothing(self):
        current = self.update._module_version()
        sent, fake = self._post(answer={"ok": True, "latest": current, "advisories": []})
        with fake:
            self.update._report()
        self.assertFalse(self.instance.update_notice)

    def test_critical_notice_posted_once(self):
        sent, fake = self._post()
        before = len(self.instance.message_ids)
        with fake:
            self.update._report()
            self.update._report(force="heartbeat")
        posted = self.instance.message_ids[:len(self.instance.message_ids) - before]
        self.assertEqual(len(posted.filtered(lambda m: "Old bug" in (m.body or ""))), 1)

    def test_settings_validate_and_save_contact(self):
        settings = self.env["res.config.settings"].create({"tally_contact_email": "not-an-email"})
        with self.assertRaises(UserError):
            settings.execute()
        settings = self.env["res.config.settings"].create({
            "tally_contact_email": "ops@acme.in", "tally_contact_phone": "+91 98765 43210"})
        settings.execute()
        self.assertEqual(self.update._contact()["email"], "ops@acme.in")
        self.assertEqual(self.env["res.config.settings"].create({}).tally_usage_reporting, "on")

    def test_names_are_sent(self):
        self.instance.tally_company = "Abc Traders Pvt Ltd"
        payload = self.update._payload("heartbeat")
        self.assertIn("Abc Traders Pvt Ltd", payload["tally_companies"])
        self.assertIn(self.env.company.name, payload["company_names"])
        row = [i for i in payload["instances"] if i["tally_company"] == "Abc Traders Pvt Ltd"]
        self.assertEqual(row[0]["company"], self.instance.company_id.name)

    def test_rename_is_reported(self):
        sent, fake = self._post()
        with fake:
            self.update._report()
            self.assertIsNone(self.update._report())
            self.instance.company_id.name = "Renamed Company Ltd"
            self.update._report()
            self.assertIsNone(self.update._report(), "a rename is reported once")
            self.instance.tally_company = "Renamed Tally Co"
            self.update._report()
        self.assertEqual([p["event"] for p in sent], ["install", "rename", "rename"])
        self.assertIn("Renamed Company Ltd", sent[1]["company_names"])
        self.assertIn("Renamed Tally Co", sent[2]["tally_companies"])

    def _answer(self, latest, advisories=()):
        self.update._store_answer({"ok": True, "latest": latest, "latest_note": "Fixes", "advisories": list(advisories),
                                  "download_url": "https://apps.odoo.com/apps/modules/{serie}/" + MODULE})
        self.update._sync_update_todos()
        ids = json.loads(self.update._param("update_todo_ids") or "[]")
        return self.env["mail.activity"].browse(ids).exists()

    def test_update_todo_once_per_version_and_cleared(self):
        admin = self.env.ref("base.user_admin")
        installed = ".".join(self.update._module_version().split(".")[2:])
        self.assertFalse(self._answer(installed), "Up to date: nobody is disturbed")
        todos = self._answer("9.9.8")
        self.assertIn(admin, todos.user_id)
        self.assertTrue(all(user.has_group("base.group_system") for user in todos.user_id))
        self.assertEqual(len(todos), len(todos.user_id))
        mine = todos.filtered(lambda a: a.user_id == admin)
        self.assertIn("9.9.8", mine.summary)
        self.assertIn("apps.odoo.com", mine.note)
        self.assertEqual(mine.date_deadline, fields.Date.context_today(mine), "Counted on the activity icon")
        self.assertEqual(self._answer("9.9.8"), todos, "Same version: no second to-do")
        mine.unlink()
        self.assertNotIn(admin, self._answer("9.9.8").user_id, "Dismissed: not asked again for this version")
        newer = self._answer("9.9.9", [{"id": "X", "severity": "critical", "title": "<b>Bug</b>", "fixed_in": "9.9.9"}])
        self.assertIn(admin, newer.user_id)
        self.assertFalse((todos - mine).exists())
        self.assertNotIn("<b>Bug</b>", newer[0].note)
        self.assertFalse(self._answer(installed), "Upgraded: the to-dos are removed")
        self.assertFalse(newer.exists())

    def test_update_todo_respects_off_switch(self):
        self.update._set("usage_reporting", "off")
        self.assertFalse(self._answer("9.9.9"))

    def test_contact_prompt_asked_once(self):
        todo = self.env.ref(MODULE + ".todo_scidecs_welcome")
        self.assertEqual(todo.sequence, 100, "Other apps' set-up screens go first")
        self.assertEqual(todo.action_id.type, "ir.actions.server")
        admin = self.env.ref("base.user_admin")
        set_config_param(self.env, ASKED, "")
        action = self.env["ir.actions.server"].browse(todo.action_id.id).with_user(admin).run()
        self.assertIn(MODULE + ".action_scidecs_welcome", action["url"])
        self.assertEqual(self.env.ref(MODULE + ".action_scidecs_welcome").res_model, "tally.welcome")
        again = self.env["tally.welcome"].with_user(admin)._welcome_action()
        self.assertNotIn("welcome", again.get("url", ""), "Asked only once")

    def test_contact_prompt_not_shown(self):
        welcome = self.env["tally.welcome"].with_user(self.env.ref("base.user_admin"))
        set_config_param(self.env, ASKED, "")
        self.update._set("contact_phone", "+91 98765 43210")
        self.assertNotIn("welcome", welcome._welcome_action().get("url", ""), "Contact known")
        self.update._set("contact_phone", "")
        self.update._set("usage_reporting", "off")
        self.assertNotIn("welcome", welcome._welcome_action().get("url", ""), "Reporting off")

    def test_contact_prompt_buttons(self):
        Welcome = self.env["tally.welcome"].with_user(self.env.ref("base.user_admin"))
        with self.assertRaises(UserError):
            Welcome.create({"contact_name": "Asha"}).action_welcome_save()
        with self.assertRaises(UserError):
            Welcome.create({"contact_email": "asha"}).action_welcome_save()
        Welcome.create({"contact_email": "asha@example.in"}).action_welcome_skip()
        self.assertFalse(self.update._contact()["email"], "Skip saves nothing")
        self.assertTrue(Welcome.create({"contact_email": "Asha@example.in"}).action_welcome_save()["type"])
        self.assertEqual(self.update._contact()["email"], "asha@example.in")
