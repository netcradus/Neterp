"""Site-independent security and functional tests for netryx.tenant_api.communication."""

from __future__ import annotations

import base64
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe

from netryx.tenant_api import communication, guards, notifications


def _throw(message, exc_type=frappe.ValidationError, **_kwargs):
	raise exc_type(message)


class TestCommunicationAPI(unittest.TestCase):
	def setUp(self):
		super().setUp()
		for target, fn in (
			("frappe.throw", _throw),
			("netryx.tenant_api.communication._", lambda m, *a, **k: m),
			("netryx.tenant_api.guards._", lambda m, *a, **k: m),
		):
			p = patch(target, side_effect=fn)
			p.start()
			self.addCleanup(p.stop)

	def test_attachment_validation_blocks_svg_exe_and_traversal(self):
		good_b64 = base64.b64encode(b"hello world").decode("ascii")
		name, data = communication._decode_attachment("../../notes.txt", good_b64)
		self.assertEqual(name, "notes.txt")
		self.assertEqual(data, b"hello world")

		for bad in ("xss.svg", "payload.html", "run.exe", "script.js"):
			with self.assertRaises(frappe.ValidationError):
				communication._decode_attachment(bad, good_b64)

		with self.assertRaises(frappe.ValidationError):
			communication._decode_attachment("empty.txt", "")

	def test_email_status_never_exposes_password(self):
		staff_ctx = {"user": "staff@t.local", "role_mode": "staff", "roles": ["Netryx Tenant Staff"]}
		fake_acct = {
			"name": "Netryx Tenant Mail",
			"email_account_name": "Netryx Tenant Mail",
			"email_id": "mail@t.local",
			"enable_outgoing": 1,
			"smtp_server": "smtp.example.com",
			"smtp_port": "587",
			"use_tls": 1,
			"use_ssl_for_outgoing": 0,
			"enable_incoming": 0,
			"email_server": "",
			"incoming_port": "993",
			"use_imap": 1,
			"use_ssl": 1,
			"awaiting_password": 1,
			"password": "SUPER_SECRET_PASSWORD",
		}
		with (
			patch.object(communication, "require_module_access", return_value=staff_ctx),
			patch.object(communication, "get_effective_doctype_permissions", return_value={"read": 1, "create": 1}),
			patch.object(communication, "_get_primary_email_account", return_value=fake_acct),
		):
			status = communication.get_email_status()
		self.assertNotIn("password", str(status).lower().replace("awaiting_password", "").replace("email account password / app password", ""))
		self.assertNotIn("SUPER_SECRET_PASSWORD", str(status))
		self.assertTrue(status["outgoing_ready"])
		self.assertFalse(status["incoming_ready"])

	def test_send_email_refuses_when_smtp_not_configured(self):
		admin_ctx = {"user": "admin@t.local", "role_mode": "admin", "account": {"email": "admin@t.local"}}
		with (
			patch.object(communication, "require_module_access", return_value=admin_ctx),
			patch.object(communication, "require_active_entitlement", return_value=admin_ctx),
			patch.object(communication, "require_doctype_permission", return_value={"read": 1, "create": 1}),
			patch.object(communication, "get_email_status", return_value={"outgoing_ready": False}),
			patch("frappe.sendmail") as mock_send,
		):
			with self.assertRaises(frappe.ValidationError):
				communication.send_email("bob@t.local", "Hello", "Test body")
			mock_send.assert_not_called()

	def test_sync_incoming_emails_honest_when_imap_missing(self):
		admin_ctx = {"user": "admin@t.local", "role_mode": "admin"}
		with (
			patch.object(communication, "require_module_access", return_value=admin_ctx),
			patch.object(communication, "require_active_entitlement", return_value=admin_ctx),
			patch.object(communication, "require_doctype_permission", return_value={"read": 1}),
			patch.object(communication, "get_email_status", return_value={"incoming_ready": False}),
		):
			res = communication.sync_incoming_emails()
		self.assertFalse(res["synced"])
		self.assertFalse(res["configured"])

		# Users without Communication read permission cannot sync or download email attachments.
		with (
			patch.object(communication, "require_module_access", return_value=admin_ctx),
			patch.object(communication, "require_active_entitlement", return_value=admin_ctx),
			patch.object(communication, "require_doctype_permission", side_effect=frappe.PermissionError("No read")),
		):
			with self.assertRaises(frappe.PermissionError):
				communication.sync_incoming_emails()
			with self.assertRaises(frappe.PermissionError):
				communication.download_email_attachment("FILE-1")

	def test_chat_direct_and_group_block_platform_user(self):
		admin_ctx = {"user": "admin@t.local", "role_mode": "admin"}
		with (
			patch.object(communication, "_require_chat_access", return_value=admin_ctx),
			patch.object(communication, "list_tenant_user_names", return_value=["admin@t.local", "staff@t.local"]),
		):
			with self.assertRaises(frappe.PermissionError):
				communication.create_direct_chat_room("Administrator")
			with self.assertRaises(frappe.PermissionError):
				communication.create_group_chat("Platform Leak", ["Administrator"])

	def test_chat_and_email_notification_deeplinks(self):
		self.assertEqual(guards.MODULE_TO_PAGE_ID["Chat"], "chat")
		self.assertEqual(guards.MODULE_TO_PAGE_ID["Email"], "email")
		staff_ctx = {"user": "staff@t.local", "role_mode": "staff", "roles": ["Netryx Tenant Staff"]}
		rows = [
			SimpleNamespace(name="N1", title=None, subject="New chat message", description="", type="Alert", read=0, from_user="admin@t.local", document_type="ChatRoom", document_name="CR-1", creation="2026-12-30"),
			SimpleNamespace(name="N2", title=None, subject="New email", description="", type="Alert", read=0, from_user="admin@t.local", document_type="Communication", document_name="COMM-1", creation="2026-12-30"),
		]
		fake_db = SimpleNamespace(table_exists=lambda dt: dt == "Notification Log", count=lambda *_a, **_k: 2, exists=lambda *_a, **_k: False)
		with (
			patch.dict(frappe.__dict__, {"db": fake_db}),
			patch.object(notifications, "require_tenant_member", return_value=staff_ctx),
			patch("frappe.get_all", side_effect=lambda dt, **_kw: rows if dt == "Notification Log" else [SimpleNamespace(name="admin@t.local", full_name="Tenant Admin", email="admin@t.local")]),
		):
			inbox = notifications.get_notifications()
		self.assertEqual(inbox["notifications"][0]["link"], "chat/CR-1")
		self.assertEqual(inbox["notifications"][1]["link"], "email/COMM-1")

	def test_chat_notification_deduplicates_unread(self):
		inserted = []

		class _FakeNotif:
			def __init__(self, payload):
				self.__dict__.update(payload)

			def insert(self, ignore_permissions=False):
				inserted.append(dict(self.__dict__))

		seen = {"n": 0}

		def _exists(dt, flt=None):
			if dt == "Notification Log":
				seen["n"] += 1
				return seen["n"] > 1
			return False

		fake_db = SimpleNamespace(table_exists=lambda dt: dt == "Notification Log", get_value=lambda *_a: "Admin", exists=_exists)
		with (
			patch.dict(frappe.__dict__, {"db": fake_db}),
			patch("frappe.get_doc", side_effect=lambda payload: _FakeNotif(payload)),
		):
			communication._notify_chat_recipients(["staff@t.local", "admin@t.local"], "admin@t.local", "CR-1", "Ops", "Hi")
			communication._notify_chat_recipients(["staff@t.local"], "admin@t.local", "CR-1", "Ops", "Hi again")
		self.assertEqual(len(inserted), 1)
		self.assertEqual(inserted[0]["for_user"], "staff@t.local")

	def test_email_account_settings_admin_only(self):
		with patch.object(communication, "require_tenant_admin", side_effect=frappe.PermissionError("Admin only")):
			with self.assertRaises(frappe.PermissionError):
				communication.save_email_account_settings(email_id="x@y.com", smtp_server="smtp.y.com")

	def test_email_visibility_isolates_bcc_and_other_users(self):
		comm = {
			"sender": "admin@t.local",
			"recipients": "sales@t.local",
			"cc": "",
			"bcc": "secret@t.local",
		}
		tenant_emails = {"admin@t.local", "sales@t.local", "staff@t.local", "secret@t.local"}
		self.assertTrue(communication._email_visible_to_user(comm, "sales@t.local", False, tenant_emails))
		self.assertFalse(communication._email_visible_to_user(comm, "staff@t.local", False, tenant_emails))
		self.assertFalse(communication._email_visible_to_user(comm, "external@other.com", False, tenant_emails))
		self.assertTrue(communication._email_visible_to_user(comm, "admin@t.local", True, tenant_emails))
		self.assertFalse(communication._email_visible_to_user({"sender": "other@ext.com", "recipients": "other2@ext.com"}, "admin@t.local", True, tenant_emails))

	def test_split_email_list_rejects_invalid_address(self):
		self.assertEqual(communication._split_email_list("a@b.com, c@d.com"), ["a@b.com", "c@d.com"])
		with self.assertRaises(frappe.ValidationError):
			communication._split_email_list("not-an-email")


if __name__ == "__main__":
	unittest.main()
