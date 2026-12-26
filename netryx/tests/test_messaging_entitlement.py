"""Focused regression tests for entitlement enforcement in netryx.messaging_api."""

from __future__ import annotations

import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe

from netryx import messaging_api
from netryx.tenant_api import guards


def _throw(message, exc_type=frappe.ValidationError, **_kwargs):
	raise exc_type(message)


class _AttrDict(dict):
	def __getattr__(self, key):
		try:
			return self[key]
		except KeyError as exc:
			raise AttributeError(key) from exc


class _FakeLock:
	def __init__(self):
		self.acquired = False
		self.released = False

	def acquire(self, blocking: bool = True):
		self.acquired = True
		return True

	def release(self):
		self.released = True


class _FakeQuery:
	def __init__(self, rows):
		self._rows = rows

	def select(self, *_args):
		return self

	def where(self, *_args):
		return self

	def orderby(self, *_args):
		return self

	def for_update(self):
		return self

	def run(self, as_dict=False):
		return self._rows


class _FakeQB:
	def __init__(self, rows):
		self._rows = rows

	def from_(self, _table):
		return _FakeQuery(self._rows)

	def Field(self, _name):
		class _Expr:
			def isin(self, _values):
				return True

		return _Expr()


def _make_db(
	*,
	current_user: str = "alice@tenant.local",
	target_user: str = "bob@tenant.local",
	room_status: str = "Active",
	participant_name: str | None = "PART-1",
	existing_doc: bool = True,
):
	def _get_value(doctype, filters_or_name, fields=None, as_dict=False):
		if doctype == "User":
			if filters_or_name in (current_user, target_user):
				if isinstance(fields, str):
					return "Alice" if filters_or_name == current_user else "Bob"
				row = _AttrDict(
					enabled=1,
					user_type="System User",
					full_name="Alice" if filters_or_name == current_user else "Bob",
					user_image=None,
				)
				return row if as_dict else tuple(row.get(f) for f in (fields or []))
			if filters_or_name == "disabled@tenant.local":
				return _AttrDict(enabled=0, user_type="System User", full_name="Disabled", user_image=None)
			if filters_or_name == "website@tenant.local":
				return _AttrDict(enabled=1, user_type="Website User", full_name="Website", user_image=None)
			return None
		if doctype == "ChatRoom":
			if room_status is None:
				return None
			row = _AttrDict(status=room_status)
			return row if as_dict else room_status
		if doctype == "ChatParticipant":
			return participant_name
		return None

	db = SimpleNamespace(
		get_value=MagicMock(side_effect=_get_value),
		exists=MagicMock(side_effect=lambda dt, flt=None: existing_doc if dt == "DocType" else participant_name),
		set_value=MagicMock(),
	)
	return db


class TestMessagingEntitlement(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls._patches = [
			patch("frappe.throw", side_effect=_throw),
			patch("netryx.tenant_api.guards._", side_effect=lambda m, *a, **k: m),
			patch("netryx.messaging_api.now_datetime", return_value=datetime(2026, 12, 26, 12, 0, 0)),
		]
		for p in cls._patches:
			p.start()
			cls.addClassCleanup(p.stop)

	def _run_blocked_statuses(self, endpoint_call):
		blocked_snapshots = (
			("Suspended", {"status": "Suspended", "entitlement_mode": "restricted"}),
			("Expired", {"status": "Expired", "entitlement_mode": "restricted"}),
			("Unknown", {"status": "Unknown", "entitlement_mode": "invalid_status"}),
			("Pending", {"status": "Pending", "entitlement_mode": "invalid_status"}),
			("", {"status": "", "entitlement_mode": "invalid_status"}),
			(None, {"status": None, "entitlement_mode": "invalid_status"}),
		)
		for label, snapshot in blocked_snapshots:
			with self.subTest(status=label):
				db = _make_db()
				cache = SimpleNamespace(make_key=MagicMock(), lock=MagicMock())
				with (
					patch.dict(
						frappe.__dict__,
						{
							"session": SimpleNamespace(user="alice@tenant.local"),
							"db": db,
							"cache": cache,
						},
					),
					patch.object(guards, "get_entitlement_snapshot", return_value=snapshot),
					patch.object(messaging_api.frappe, "get_doc") as mock_get_doc,
				):
					with self.assertRaises(frappe.PermissionError):
						endpoint_call()
					cache.lock.assert_not_called()
					mock_get_doc.assert_not_called()
					db.set_value.assert_not_called()

	def test_start_direct_chat_blocks_disallowed_entitlement_statuses(self):
		self._run_blocked_statuses(lambda: messaging_api.start_direct_chat("bob@tenant.local"))

	def test_send_message_blocks_disallowed_entitlement_statuses(self):
		self._run_blocked_statuses(lambda: messaging_api.send_message("ROOM-1", "Hello"))

	def test_mark_read_blocks_disallowed_entitlement_statuses(self):
		self._run_blocked_statuses(lambda: messaging_api.mark_read("ROOM-1"))

	def test_start_direct_chat_allows_active_and_not_configured(self):
		for label, snapshot in (
			("Active", {"status": "Active", "entitlement_mode": "all_included"}),
			("Not Configured", {"status": "Not Configured", "entitlement_mode": "default_unconfigured"}),
			("Missing DocType", {"status": "Not Configured", "entitlement_mode": "missing"}),
		):
			with self.subTest(status=label):
				db = _make_db()
				fake_lock = _FakeLock()
				cache = SimpleNamespace(
					make_key=lambda key: f"site:{key}",
					lock=MagicMock(return_value=fake_lock),
				)
				inserted_docs = []

				def _make_doc(payload):
					doc = SimpleNamespace(**payload)
					if payload["doctype"] == "ChatRoom":
						doc.name = "ROOM-NEW"
					else:
						doc.name = f"PART-{len(inserted_docs)}"
					doc.insert = MagicMock()
					inserted_docs.append(doc)
					return doc

				with (
					patch.dict(
						frappe.__dict__,
						{
							"session": SimpleNamespace(user="alice@tenant.local"),
							"db": db,
							"cache": cache,
							"qb": _FakeQB([{"name": "alice@tenant.local"}, {"name": "bob@tenant.local"}]),
						},
					),
					patch.object(guards, "get_entitlement_snapshot", return_value=snapshot),
					patch.object(guards, "require_tenant_admin", side_effect=AssertionError("must not require admin")),
					patch.object(guards, "require_tenant_member", side_effect=AssertionError("must not require tenant role")),
					patch.object(messaging_api, "_find_existing_direct_room", return_value=None),
					patch.object(messaging_api.frappe, "get_doc", side_effect=_make_doc),
				):
					result = messaging_api.start_direct_chat("bob@tenant.local")

				self.assertEqual(result["room"], "ROOM-NEW")
				self.assertFalse(result["existing"])
				self.assertEqual(result["participant"]["email"], "bob@tenant.local")
				self.assertTrue(fake_lock.acquired)
				self.assertTrue(fake_lock.released)
				self.assertEqual(len(inserted_docs), 3)
				for doc in inserted_docs:
					doc.insert.assert_called_once_with(ignore_permissions=True)

	def test_send_message_allows_active_and_not_configured(self):
		for label, snapshot in (
			("Active", {"status": "Active", "entitlement_mode": "explicit"}),
			("Not Configured", {"status": "Not Configured", "entitlement_mode": "default_unconfigured"}),
			("Missing DocType", {"status": "Not Configured", "entitlement_mode": "missing"}),
		):
			with self.subTest(status=label):
				db = _make_db()
				created = SimpleNamespace(name="MSG-1", insert=MagicMock())
				with (
					patch.dict(
						frappe.__dict__,
						{
							"session": SimpleNamespace(user="alice@tenant.local"),
							"db": db,
						},
					),
					patch.object(guards, "get_entitlement_snapshot", return_value=snapshot),
					patch.object(guards, "require_tenant_admin", side_effect=AssertionError("must not require admin")),
					patch.object(guards, "require_tenant_member", side_effect=AssertionError("must not require tenant role")),
					patch.object(messaging_api.frappe, "get_doc", return_value=created),
				):
					result = messaging_api.send_message("ROOM-1", "Hi team")

				self.assertEqual(result["name"], "MSG-1")
				self.assertEqual(result["room"], "ROOM-1")
				self.assertEqual(result["content"], "Hi team")
				self.assertTrue(result["is_mine"])
				created.insert.assert_called_once_with(ignore_permissions=True)
				db.set_value.assert_called_once_with(
					"ChatRoom",
					"ROOM-1",
					"last_message_at",
					datetime(2026, 12, 26, 12, 0, 0),
				)

	def test_mark_read_allows_active_and_not_configured(self):
		for label, snapshot in (
			("Active", {"status": "Active", "entitlement_mode": "all_included"}),
			("Not Configured", {"status": "Not Configured", "entitlement_mode": "default_unconfigured"}),
			("Missing DocType", {"status": "Not Configured", "entitlement_mode": "missing"}),
		):
			with self.subTest(status=label):
				db = _make_db()
				with (
					patch.dict(
						frappe.__dict__,
						{
							"session": SimpleNamespace(user="alice@tenant.local"),
							"db": db,
						},
					),
					patch.object(guards, "get_entitlement_snapshot", return_value=snapshot),
					patch.object(guards, "require_tenant_admin", side_effect=AssertionError("must not require admin")),
					patch.object(guards, "require_tenant_member", side_effect=AssertionError("must not require tenant role")),
				):
					result = messaging_api.mark_read("ROOM-1")

				self.assertEqual(result["room"], "ROOM-1")
				self.assertEqual(result["last_read_at"], datetime(2026, 12, 26, 12, 0, 0))
				db.set_value.assert_called_once_with(
					"ChatParticipant",
					"PART-1",
					"last_read_at",
					datetime(2026, 12, 26, 12, 0, 0),
				)

	def test_existing_auth_checks_run_before_entitlement_check(self):
		invalid_users = ("Guest", "", "Administrator", "disabled@tenant.local", "website@tenant.local")
		endpoints = (
			("start_direct_chat", lambda: messaging_api.start_direct_chat("bob@tenant.local")),
			("send_message", lambda: messaging_api.send_message("ROOM-1", "Hello")),
			("mark_read", lambda: messaging_api.mark_read("ROOM-1")),
		)
		for ep_name, ep_call in endpoints:
			for user in invalid_users:
				with self.subTest(endpoint=ep_name, user=user):
					db = _make_db()
					with (
						patch.dict(
							frappe.__dict__,
							{
								"session": SimpleNamespace(user=user),
								"db": db,
							},
						),
						patch.object(guards, "get_entitlement_snapshot") as mock_snap,
					):
						with self.assertRaises(frappe.PermissionError):
							ep_call()
						mock_snap.assert_not_called()

	def test_participant_and_room_validation_preserved_when_active(self):
		active = {"status": "Active", "entitlement_mode": "all_included"}

		# Non-participant blocked on send_message and mark_read
		db_no_part = _make_db(participant_name=None)
		with (
			patch.dict(frappe.__dict__, {"session": SimpleNamespace(user="alice@tenant.local"), "db": db_no_part}),
			patch.object(guards, "get_entitlement_snapshot", return_value=active),
			patch.object(messaging_api.frappe, "get_doc") as mock_get_doc,
		):
			with self.assertRaises(frappe.PermissionError):
				messaging_api.send_message("ROOM-1", "Hello")
			with self.assertRaises(frappe.PermissionError):
				messaging_api.mark_read("ROOM-1")
			mock_get_doc.assert_not_called()
			db_no_part.set_value.assert_not_called()

		# Inactive room blocked on send_message and mark_read
		db_inactive = _make_db(room_status="Archived")
		with (
			patch.dict(frappe.__dict__, {"session": SimpleNamespace(user="alice@tenant.local"), "db": db_inactive}),
			patch.object(guards, "get_entitlement_snapshot", return_value=active),
		):
			with self.assertRaises(frappe.ValidationError):
				messaging_api.send_message("ROOM-1", "Hello")
			with self.assertRaises(frappe.ValidationError):
				messaging_api.mark_read("ROOM-1")
			db_inactive.set_value.assert_not_called()

		# Self-chat and unavailable target remain rejected on start_direct_chat
		db_ok = _make_db()
		with (
			patch.dict(frappe.__dict__, {"session": SimpleNamespace(user="alice@tenant.local"), "db": db_ok}),
			patch.object(guards, "get_entitlement_snapshot", return_value=active),
		):
			with self.assertRaises(frappe.ValidationError):
				messaging_api.start_direct_chat("alice@tenant.local")
			with self.assertRaises(frappe.ValidationError):
				messaging_api.start_direct_chat("Administrator")
			with self.assertRaises(frappe.ValidationError):
				messaging_api.start_direct_chat("website@tenant.local")

	def test_get_messages_remains_readable_when_suspended(self):
		db = _make_db()
		suspended = {"status": "Suspended", "entitlement_mode": "restricted"}
		sample_messages = [
			_AttrDict(name="MSG-1", sender="alice@tenant.local", content="Hi", sent_at=datetime(2026, 12, 26, 12, 0, 0))
		]
		with (
			patch.dict(frappe.__dict__, {"session": SimpleNamespace(user="alice@tenant.local"), "db": db}),
			patch.object(guards, "get_entitlement_snapshot", return_value=suspended),
			patch.object(messaging_api.frappe, "get_all", return_value=sample_messages),
		):
			result = messaging_api.get_messages("ROOM-1")
		self.assertEqual(len(result), 1)
		self.assertEqual(result[0]["name"], "MSG-1")


if __name__ == "__main__":
	unittest.main()
