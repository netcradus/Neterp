"""Focused regression tests for Netryx P0.1 low-risk security follow-ups (Findings 1-8)."""

from __future__ import annotations

import io
import math
import unittest
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe
from PIL import Image

from netryx import api as shared_api
from netryx.tenant_api import branding, guards, roles, users


def _throw(message, exc_type=frappe.ValidationError, **_kwargs):
	raise exc_type(message)


def _make_image(fmt: str, size: tuple[int, int] = (16, 16), color=(253, 112, 4, 255)) -> bytes:
	buf = io.BytesIO()
	img = Image.new("RGBA", size, color)
	if fmt == "ICO":
		img.save(buf, format="ICO", sizes=[size])
	elif fmt == "JPEG":
		img.convert("RGB").save(buf, format="JPEG")
	else:
		img.save(buf, format=fmt)
	return buf.getvalue()


class _FakeLock:
	def __init__(self, *, acquire_result: bool = True, release_exc: Exception | None = None):
		self._acquire_result = acquire_result
		self._release_exc = release_exc
		self.acquired = False
		self.released = False

	def acquire(self, blocking: bool = True):
		self.acquired = self._acquire_result
		return self._acquire_result

	def release(self):
		self.released = True
		if self._release_exc is not None:
			raise self._release_exc


class TestP01SecurityFollowups(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls._patches = [
			patch("frappe.throw", side_effect=_throw),
			patch("netryx.tenant_api.branding._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.roles._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.guards._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.users._", side_effect=lambda m, *a, **k: m),
		]
		for p in cls._patches:
			p.start()
			cls.addClassCleanup(p.stop)

	# ------------------------------------------------------------------
	# Finding 1: Cross-kind branding asset URL validation
	# ------------------------------------------------------------------

	def test_finding1_cross_kind_asset_url_validation(self):
		for good in ("/files/logo.png", "/files/logo.jpg", "/files/logo.jpeg", "/files/logo.webp", "/assets/netryx/logo.png"):
			with self.subTest(kind="logo", good=good):
				self.assertTrue(branding._is_safe_asset_url(good, kind="logo"))

		for good in ("/files/fav.png", "/files/fav.ico", "/assets/netryx/favicon.ico"):
			with self.subTest(kind="favicon", good=good):
				self.assertTrue(branding._is_safe_asset_url(good, kind="favicon"))

		# Cross-kind extensions rejected
		self.assertFalse(branding._is_safe_asset_url("/files/fav.ico", kind="logo"))
		self.assertFalse(branding._is_safe_asset_url("/files/logo.jpg", kind="favicon"))
		self.assertFalse(branding._is_safe_asset_url("/files/logo.jpeg", kind="favicon"))
		self.assertFalse(branding._is_safe_asset_url("/files/logo.webp", kind="favicon"))

		# Encoded traversal rejected for both kinds
		for bad in ("/files/%2e%2e/logo.png", "/files/%252e%252e/fav.ico", "/files/a%5cb.png"):
			with self.subTest(bad=bad):
				self.assertFalse(branding._is_safe_asset_url(bad, kind="logo"))
				self.assertFalse(branding._is_safe_asset_url(bad, kind="favicon"))

		# save_branding enforces per-kind URL validation
		fake_doc = SimpleNamespace(business_name="Acme", logo="", favicon="", save=MagicMock())
		with (
			patch.object(branding, "require_tenant_admin", return_value={"user": "a@t.local", "role_mode": "admin"}),
			patch.object(branding, "require_active_entitlement"),
			patch.object(branding.frappe, "db", SimpleNamespace(exists=lambda *_a: True, commit=MagicMock())),
			patch.object(branding.frappe, "get_single", return_value=fake_doc),
		):
			with self.assertRaises(frappe.ValidationError):
				branding.save_branding(logo="/files/icon.ico")
			with self.assertRaises(frappe.ValidationError):
				branding.save_branding(favicon="/files/photo.jpg")
			fake_doc.save.assert_not_called()

	# ------------------------------------------------------------------
	# Finding 2: Robust Pillow decoding & full-payload active-content scan
	# ------------------------------------------------------------------

	def test_finding2_pillow_decoding_and_active_content_scan(self):
		valid_png = _make_image("PNG")
		valid_jpg = _make_image("JPEG")
		branding._validate_image_content(valid_png, ".png", "image/png", "logo")
		branding._validate_image_content(valid_jpg, ".jpg", "image/jpeg", "logo")

		# Invalid, truncated, and disguised payloads rejected
		for label, payload, ext, mime in (
			("garbage", b"\x89PNG\r\n\x1a\n" + b"\x00" * 32, ".png", "image/png"),
			("truncated_png", valid_png[: len(valid_png) // 2], ".png", "image/png"),
			("html_as_png", b"<html><body>xss</body></html>", ".png", "image/png"),
			("svg_as_png", b"<svg xmlns='http://www.w3.org/2000/svg'></svg>", ".png", "image/png"),
			("polyglot_after_512", valid_png + b"\x00" * 600 + b"<script>alert(1)</script>", ".png", "image/png"),
			("svg_after_512", valid_jpg + b"\x00" * 600 + b"<svg onload=alert(1)>", ".jpg", "image/jpeg"),
		):
			with self.subTest(case=label):
				with self.assertRaises(frappe.ValidationError):
					branding._validate_image_content(payload, ext, mime, "logo")

	def test_finding2_upload_size_boundary(self):
		valid_png = _make_image("PNG")
		# Pad with PNG comment bytes (no active markers) up to exact 2 MB / 2 MB + 1
		exact_2mb = valid_png + b"\x00" * (branding.MAX_BRANDING_BYTES - len(valid_png))
		over_2mb = exact_2mb + b"\x00"

		def _call_upload(data: bytes, filename: str = "logo.png", mime: str = "image/png"):
			fake_upload = SimpleNamespace(filename=filename, mimetype=mime, stream=io.BytesIO(data))
			fake_file = SimpleNamespace(file_url="/files/logo.png", save=MagicMock())
			fake_profile = SimpleNamespace(business_name="Acme", set=MagicMock(), save=MagicMock())
			with (
				patch.object(branding, "require_tenant_admin", return_value={"user": "a@t.local", "role_mode": "admin"}),
				patch.object(branding, "require_active_entitlement"),
				patch.object(branding, "record_admin_audit"),
				patch.object(branding, "get_branding_snapshot", return_value={"logo": "/files/logo.png"}),
				patch.dict(
					frappe.__dict__,
					{
						"db": SimpleNamespace(exists=lambda *_a: True, commit=MagicMock()),
						"request": SimpleNamespace(files={"file": fake_upload}),
					},
				),
				patch.object(branding.frappe, "get_doc", return_value=fake_file),
				patch.object(branding.frappe, "get_single", return_value=fake_profile),
			):
				return branding.upload_branding_asset("logo")

		res = _call_upload(exact_2mb)
		self.assertEqual(res["file_url"], "/files/logo.png")
		with self.assertRaises(frappe.ValidationError):
			_call_upload(over_2mb)

	def test_finding2_reencodes_and_strips_trailing_polyglot_payloads(self):
		valid_png = _make_image("PNG")
		captured_payloads: list[bytes] = []
		for label, trailing in (
			("img_xss", b"<img src=x onerror=alert(1)>"),
			("iframe", b"<iframe src=https://evil.example></iframe>"),
			("php", b"<?php system($_GET['c']); ?>"),
			("zip", b"PK\x03\x04trailing"),
		):
			with self.subTest(payload=label):
				combined = valid_png + trailing
				fake_upload = SimpleNamespace(filename="logo.png", mimetype="image/png", stream=io.BytesIO(combined))
				fake_file = SimpleNamespace(file_url="/files/logo.png", save=MagicMock())
				fake_profile = SimpleNamespace(business_name="Acme", set=MagicMock(), save=MagicMock())

				def _capture_doc(doc_dict):
					captured_payloads.append(doc_dict["content"])
					return fake_file

				with (
					patch.object(branding, "require_tenant_admin", return_value={"user": "a@t.local", "role_mode": "admin"}),
					patch.object(branding, "require_active_entitlement"),
					patch.object(branding, "record_admin_audit"),
					patch.object(branding, "get_branding_snapshot", return_value={"logo": "/files/logo.png"}),
					patch.dict(
						frappe.__dict__,
						{
							"db": SimpleNamespace(exists=lambda *_a: True, commit=MagicMock()),
							"request": SimpleNamespace(files={"file": fake_upload}),
						},
					),
					patch.object(branding.frappe, "get_doc", side_effect=_capture_doc),
					patch.object(branding.frappe, "get_single", return_value=fake_profile),
				):
					branding.upload_branding_asset("logo")

				stored = captured_payloads[-1]
				self.assertNotIn(trailing, stored)
				self.assertNotEqual(stored, combined)
				with Image.open(io.BytesIO(stored)) as verify_img:
					self.assertEqual(verify_img.format, "PNG")
					verify_img.load()

	def test_finding2_strict_per_extension_mime_matching(self):
		valid_png = _make_image("PNG")
		valid_jpg = _make_image("JPEG")
		valid_ico = _make_image("ICO")
		valid_webp = _make_image("WEBP")

		# Valid exact pairs accepted
		branding._validate_image_content(valid_png, ".png", "image/png", "logo")
		branding._validate_image_content(valid_png, ".png", "image/png", "favicon")
		branding._validate_image_content(valid_jpg, ".jpg", "image/jpeg", "logo")
		branding._validate_image_content(valid_webp, ".webp", "image/webp", "logo")
		branding._validate_image_content(valid_ico, ".ico", "image/x-icon", "favicon")
		branding._validate_image_content(valid_ico, ".ico", "image/vnd.microsoft.icon", "favicon")

		# Mismatched MIME vs extension rejected even within the same kind
		for label, data, ext, mime, kind in (
			("png_with_jpeg_mime", valid_png, ".png", "image/jpeg", "logo"),
			("png_with_ico_mime", valid_png, ".png", "image/x-icon", "favicon"),
			("jpg_with_png_mime", valid_jpg, ".jpg", "image/png", "logo"),
			("ico_with_png_mime", valid_ico, ".ico", "image/png", "favicon"),
			("webp_with_jpeg_mime", valid_webp, ".webp", "image/jpeg", "logo"),
		):
			with self.subTest(case=label):
				with self.assertRaises(frappe.ValidationError):
					branding._validate_image_content(data, ext, mime, kind)

	# ------------------------------------------------------------------
	# Finding 3: octet-stream handling & harmless filenames
	# ------------------------------------------------------------------

	def test_finding3_octet_stream_and_filename_edge_cases(self):
		valid_png = _make_image("PNG")
		# Valid PNG with octet-stream passes after magic-byte + active + Pillow checks
		branding._validate_image_content(valid_png, ".png", "application/octet-stream", "logo")
		# Corrupt bytes with octet-stream still rejected
		with self.assertRaises(frappe.ValidationError):
			branding._validate_image_content(b"\x89PNG\r\n\x1a\ncorrupt", ".png", "application/octet-stream", "logo")

		# Harmless double-dot filename allowed; traversal rejected
		self.assertTrue(branding._is_safe_upload_filename("my..logo.png"))
		self.assertTrue(branding._is_safe_upload_filename("company.v1.2.png"))
		for bad in ("../evil.png", "..\\evil.png", "%2e%2e/evil.png", "%2e%2e%2fevil.png", "..", ".", "sub/logo.png", "a\x00.png"):
			with self.subTest(bad_filename=bad):
				self.assertFalse(branding._is_safe_upload_filename(bad))

	# ------------------------------------------------------------------
	# Finding 4: Strict role permission numeric validation
	# ------------------------------------------------------------------

	def test_finding4_role_permission_value_validation(self):
		for good, expected in ((0, 0), (1, 1), (2, 1), (-1, 1), ("0", 0), ("1", 1), (" 0 ", 0)):
			with self.subTest(good=good):
				self.assertEqual(roles._parse_permission_flag(good), expected)

		for bad in (None, True, False, "", "   ", "abc", 1.5, 1.0, "1.5", math.nan, math.inf, -math.inf, "NaN", "Infinity"):
			with self.subTest(bad=bad):
				with self.assertRaises(frappe.ValidationError):
					roles._parse_permission_flag(bad)

		with (
			patch.object(roles, "require_tenant_admin", return_value={"user": "a@t.local", "role_mode": "admin"}),
			patch.object(roles, "require_active_entitlement"),
			patch.object(roles, "_assert_tenant_manageable_role", return_value="Netryx Tenant Staff"),
			patch.object(roles, "_allowed_permission_doctypes", return_value=["Netryx Customer"]),
			patch.object(roles, "setup_custom_perms") as mock_setup,
		):
			with self.assertRaises(frappe.ValidationError):
				roles.update_role_permission("Netryx Tenant Staff", "Netryx Customer", "read", "abc")
			mock_setup.assert_not_called()

	# ------------------------------------------------------------------
	# Finding 5: Redis lock release logging without masking original error
	# ------------------------------------------------------------------

	def test_finding5_lock_release_error_handling(self):
		# Normal release: no log_error call
		ok_lock = _FakeLock(acquire_result=True)
		with (
			patch.dict(frappe.__dict__, {"local": SimpleNamespace(site="t.local"), "cache": SimpleNamespace(lock=lambda *_a, **_k: ok_lock)}),
			patch.object(guards.frappe, "log_error") as mock_log,
		):
			with guards.acquire_user_management_lock():
				pass
			mock_log.assert_not_called()
		self.assertTrue(ok_lock.acquired and ok_lock.released)

		# Release exception after success: logged safely, does not crash
		rel_lock = _FakeLock(acquire_result=True, release_exc=RuntimeError("redis dropped"))
		with (
			patch.dict(frappe.__dict__, {"local": SimpleNamespace(site="t.local"), "cache": SimpleNamespace(lock=lambda *_a, **_k: rel_lock)}),
			patch.object(guards.frappe, "log_error") as mock_log,
		):
			with guards.acquire_user_management_lock():
				result = "ok"
			self.assertEqual(result, "ok")
			mock_log.assert_called_once()

		# Release exception during propagating exception: original ValueError NOT masked
		rel_lock2 = _FakeLock(acquire_result=True, release_exc=RuntimeError("ttl expired"))
		with (
			patch.dict(frappe.__dict__, {"local": SimpleNamespace(site="t.local"), "cache": SimpleNamespace(lock=lambda *_a, **_k: rel_lock2)}),
			patch.object(guards.frappe, "log_error") as mock_log,
		):
			with self.assertRaisesRegex(ValueError, "original failure"):
				with guards.acquire_user_management_lock():
					raise ValueError("original failure")
			mock_log.assert_called_once()

		# Lock acquisition failure raises ValidationError
		busy_lock = _FakeLock(acquire_result=False)
		with patch.dict(frappe.__dict__, {"local": SimpleNamespace(site="t.local"), "cache": SimpleNamespace(lock=lambda *_a, **_k: busy_lock)}):
			with self.assertRaises(frappe.ValidationError):
				with guards.acquire_user_management_lock():
					pass
		self.assertFalse(busy_lock.released)

	# ------------------------------------------------------------------
	# Finding 6: Locked role validation inside update_user()
	# ------------------------------------------------------------------

	def test_finding6_update_user_uses_locked_custom_role_snapshot(self):
		# Locked snapshot says custom role "Buyer" is NO LONGER enabled (empty custom_roles)
		snap = (
			{"admin@t.local": 1, "staff@t.local": 1},
			{"admin@t.local": {"Netryx Tenant Admin"}, "staff@t.local": {"Netryx Tenant Staff"}},
			[],
		)
		active_ent = {"status": "Active", "entitlement_mode": "all_included", "user_limit": 10, "modules": []}
		with (
			patch.object(users, "require_tenant_admin", return_value={"user": "admin@t.local", "role_mode": "admin"}),
			patch.object(users, "require_active_entitlement"),
			patch.object(users, "assert_manageable_tenant_user"),
			patch.object(users, "acquire_user_management_lock", return_value=nullcontext()),
			patch.object(users, "refresh_user_management_snapshot"),
			patch.object(users, "read_locked_user_role_snapshot", return_value=snap),
			patch.object(users, "get_entitlement_snapshot", return_value=active_ent),
			# Unlocked lookup must NOT be consulted when locked snapshot is passed
			patch.object(guards, "get_custom_tenant_roles", side_effect=AssertionError("must use locked custom_roles")),
			patch.object(users.frappe, "get_doc") as mock_get_doc,
		):
			with self.assertRaises(frappe.PermissionError):
				users.update_user("staff@t.local", role="Buyer")
			with self.assertRaises(frappe.PermissionError):
				users.update_user("staff@t.local", role="System Manager")
			mock_get_doc.assert_not_called()

	# ------------------------------------------------------------------
	# Finding 7: Consistent PermissionError for Website User & unsupported accounts
	# ------------------------------------------------------------------

	def test_finding7_assert_manageable_tenant_user_from_snapshot_errors(self):
		snap = (
			{"admin@t.local": 1, "staff@t.local": 1, "sysmgr@t.local": 1, "Administrator": 1},
			{
				"admin@t.local": {"Netryx Tenant Admin"},
				"staff@t.local": {"Netryx Tenant Staff"},
				"sysmgr@t.local": {"System Manager", "Netryx Tenant Staff"},
				"Administrator": {"Administrator", "System Manager"},
			},
			["Buyer"],
		)
		# Valid tenant users pass
		guards.assert_manageable_tenant_user_from_snapshot("admin@t.local", snap)
		guards.assert_manageable_tenant_user_from_snapshot("staff@t.local", snap)

		# Website User / unsupported / protected / platform all raise PermissionError (never DoesNotExistError)
		for blocked in ("website@t.local", "Guest", "Administrator", "sysmgr@t.local", ""):
			with self.subTest(user=blocked):
				with self.assertRaises(frappe.PermissionError):
					guards.assert_manageable_tenant_user_from_snapshot(blocked, snap)

	# ------------------------------------------------------------------
	# Finding 8: Self-service account endpoints & deletion audit
	# ------------------------------------------------------------------

	def test_finding8_self_service_profile_and_password_endpoints(self):
		# Guest blocked
		with patch.dict(frappe.__dict__, {"session": SimpleNamespace(user="Guest")}):
			with self.assertRaises(frappe.AuthenticationError):
				shared_api.get_my_profile()

		user_doc = SimpleNamespace(
			name="staff@t.local",
			full_name="Staff User",
			first_name="Staff",
			middle_name="",
			last_name="User",
			email="staff@t.local",
			birth_date="1995-01-10",
			user_image="",
			phone="123",
			mobile_no="456",
			location="Delhi",
			bio="Hi",
			roles=["Netryx Tenant Staff"],
			enabled=1,
			user_type="System User",
			save=MagicMock(),
		)
		with (
			patch.dict(frappe.__dict__, {"session": SimpleNamespace(user="staff@t.local")}),
			patch.object(shared_api, "today", return_value="2026-12-26"),
			patch.object(guards, "get_entitlement_snapshot", return_value={"status": "Suspended", "entitlement_mode": "restricted"}),
			patch.object(shared_api.frappe, "get_doc", return_value=user_doc),
		):
			prof = shared_api.get_my_profile()
			self.assertEqual(prof["email"], "staff@t.local")

			updated = shared_api.update_my_profile(first_name="Updated", location="Mumbai", bio="Hello")
			self.assertEqual(updated["first_name"], "Updated")
			self.assertEqual(user_doc.roles, ["Netryx Tenant Staff"])
			self.assertEqual(user_doc.enabled, 1)
			self.assertEqual(user_doc.user_type, "System User")
			self.assertEqual(user_doc.email, "staff@t.local")
			user_doc.save.assert_called_once_with(ignore_permissions=True)

			# Disallowed extra kwargs (privilege escalation attempt) rejected by Python signature
			with self.assertRaises(TypeError):
				shared_api.update_my_profile(first_name="X", roles=["System Manager"])

			# Future birth date & blank first_name rejected
			with self.assertRaises(frappe.ValidationError):
				shared_api.update_my_profile(first_name="   ")
			with self.assertRaises(frappe.ValidationError):
				shared_api.update_my_profile(first_name="Staff", birth_date="2099-01-01")

			# Password change requires old_password and logs out all sessions
			with self.assertRaises(frappe.ValidationError):
				shared_api.change_my_password("", "NewStrongPass!1")
			with patch("frappe.core.doctype.user.user.update_password", return_value={"ok": True}) as mock_upd_pw:
				res = shared_api.change_my_password("OldPass!1", "NewStrongPass!1")
				self.assertEqual(res, {"ok": True})
				mock_upd_pw.assert_called_once_with(
					new_password="NewStrongPass!1",
					old_password="OldPass!1",
					logout_all_sessions=1,
				)

	def test_finding8_delete_my_account_emits_audit_before_delete(self):
		call_order: list[str] = []
		snap = (
			{"admin1@t.local": 1, "staff@t.local": 1},
			{"admin1@t.local": {"Netryx Tenant Admin"}, "staff@t.local": {"Netryx Tenant Staff"}},
			[],
		)
		fake_lock = _FakeLock(acquire_result=True)
		with (
			patch.object(shared_api, "_current_user_doc"),
			patch.dict(
				frappe.__dict__,
				{
					"session": SimpleNamespace(user="staff@t.local"),
					"local": SimpleNamespace(site="t.local", login_manager=MagicMock()),
					"cache": SimpleNamespace(lock=lambda *_a, **_k: fake_lock),
					"db": SimpleNamespace(commit=lambda: call_order.append("commit")),
				},
			),
			patch.object(shared_api, "refresh_user_management_snapshot"),
			patch.object(shared_api, "read_locked_user_role_snapshot", return_value=snap),
			patch.object(shared_api, "record_admin_audit", side_effect=lambda *a, **k: call_order.append(("audit", a, k))) as mock_audit,
			patch.object(shared_api.frappe, "delete_doc", side_effect=lambda *a, **k: call_order.append("delete")),
		):
			res = shared_api.delete_my_account("MyPassword!1", "DELETE MY ACCOUNT")

		self.assertTrue(res["success"])
		self.assertEqual(call_order[0][0], "audit")
		self.assertEqual(call_order[1], "delete")
		self.assertEqual(call_order[2], "commit")
		audit_args, audit_kwargs = mock_audit.call_args
		self.assertEqual(audit_args[0], "Users")
		self.assertEqual(audit_args[1], "Account Self-Deleted")
		self.assertNotIn("MyPassword!1", str(audit_args))
		self.assertEqual(audit_kwargs["reference_doctype"], guards.PROFILE_DOCTYPE)


if __name__ == "__main__":
	unittest.main()
