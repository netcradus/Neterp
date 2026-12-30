"""Site-independent security unit tests for P0.3.1 (Super Admin, Backup & Usage APIs)."""

from __future__ import annotations

import base64
import io
import math
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe
from PIL import Image

from netryx import backup_api, super_admin_api, usage_api
from netryx.tenant_api import branding, guards


def _throw(message, exc_type=frappe.ValidationError, **_kwargs):
	raise exc_type(message)


def _data_url(fmt: str, mime: str, *, size=(16, 16), trailer: bytes = b"") -> str:
	buf = io.BytesIO()
	img = Image.new("RGBA", size, (25, 130, 220, 255))
	if fmt == "JPEG":
		img = img.convert("RGB")
	if fmt == "ICO":
		img.save(buf, format="ICO", sizes=[size])
	else:
		img.save(buf, format=fmt)
	raw = buf.getvalue() + trailer
	return f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")


class TestP031SuperAdminBackupUsage(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls._patches = [
			patch("frappe.throw", side_effect=_throw),
			patch("netryx.tenant_api.guards._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.branding._", side_effect=lambda m, *a, **k: m),
			patch("netryx.super_admin_api._", side_effect=lambda m, *a, **k: m),
			patch("netryx.backup_api._", side_effect=lambda m, *a, **k: m),
			patch("netryx.usage_api._", side_effect=lambda m, *a, **k: m),
		]
		for p in cls._patches:
			p.start()
			cls.addClassCleanup(p.stop)

	# ------------------------------------------------------------------
	# 1. Super Admin authorization (guards.require_super_admin)
	# ------------------------------------------------------------------

	def test_require_super_admin_rejects_disabled_website_and_tenant_admin(self):
		# Guest
		with patch.dict(frappe.__dict__, {"session": SimpleNamespace(user="Guest")}):
			with self.assertRaises(frappe.PermissionError):
				guards.require_super_admin()

		# Disabled System User with Netryx Super Admin role
		disabled_acct = SimpleNamespace(
			name="super@t.local", enabled=0, user_type="System User",
			full_name="S", first_name="S", last_name="", email="super@t.local", user_image="",
		)
		with (
			patch.dict(frappe.__dict__, {"session": SimpleNamespace(user="super@t.local"), "db": SimpleNamespace(get_value=lambda *_a, **_k: disabled_acct)}),
			patch.object(guards.frappe, "get_roles", return_value=["Netryx Super Admin"]),
		):
			with self.assertRaises(frappe.PermissionError):
				guards.require_super_admin()

		# Website User with System Manager role
		web_acct = SimpleNamespace(
			name="web@t.local", enabled=1, user_type="Website User",
			full_name="W", first_name="W", last_name="", email="web@t.local", user_image="",
		)
		with (
			patch.dict(frappe.__dict__, {"session": SimpleNamespace(user="web@t.local"), "db": SimpleNamespace(get_value=lambda *_a, **_k: web_acct)}),
			patch.object(guards.frappe, "get_roles", return_value=["System Manager"]),
		):
			with self.assertRaises(frappe.PermissionError):
				guards.require_super_admin()

		# Enabled Tenant Admin with misconfigured System Manager role resolves to "admin", NOT "super"
		admin_acct = SimpleNamespace(
			name="admin@t.local", enabled=1, user_type="System User",
			full_name="A", first_name="A", last_name="", email="admin@t.local", user_image="",
		)
		with (
			patch.dict(frappe.__dict__, {"session": SimpleNamespace(user="admin@t.local"), "db": SimpleNamespace(get_value=lambda *_a, **_k: admin_acct)}),
			patch.object(guards.frappe, "get_roles", return_value=["Netryx Tenant Admin", "System Manager"]),
		):
			with self.assertRaises(frappe.PermissionError):
				guards.require_super_admin()

	def test_require_super_admin_allows_active_netryx_super_admin(self):
		super_acct = SimpleNamespace(
			name="super@t.local", enabled=1, user_type="System User",
			full_name="Super", first_name="Super", last_name="", email="super@t.local", user_image="",
		)
		with (
			patch.dict(frappe.__dict__, {"session": SimpleNamespace(user="super@t.local"), "db": SimpleNamespace(get_value=lambda *_a, **_k: super_acct)}),
			patch.object(guards.frappe, "get_roles", return_value=["Netryx Super Admin"]),
		):
			ctx = guards.require_super_admin()
		self.assertEqual(ctx["role_mode"], "super")
		self.assertEqual(ctx["user"], "super@t.local")

	def test_apis_enforce_require_super_admin(self):
		for fn in (
			lambda: super_admin_api.list_plans(),
			lambda: super_admin_api.get_platform_settings(),
			lambda: backup_api.get_backup_overview(),
			lambda: backup_api.create_backup(),
			lambda: backup_api.download_backup("20261227_000000-site-database.sql.gz"),
			lambda: usage_api.get_usage_overview(),
			lambda: usage_api.save_platform_limits(10, 5),
		):
			with self.subTest(fn=fn):
				with (
					patch.object(super_admin_api, "require_super_admin", side_effect=frappe.PermissionError("denied")),
					patch.object(backup_api, "require_super_admin", side_effect=frappe.PermissionError("denied")),
					patch.object(usage_api, "require_super_admin", side_effect=frappe.PermissionError("denied")),
				):
					with self.assertRaises(frappe.PermissionError):
						fn()

	# ------------------------------------------------------------------
	# 2. Super Admin branding upload & /files/ path hardening
	# ------------------------------------------------------------------

	def test_brand_image_accepts_and_reencodes_valid_images(self):
		tenant = SimpleNamespace(name="T-001")
		saved_calls = []

		def _fake_save(fname, content, dt, dn, is_private=0):
			saved_calls.append((fname, content, dt, dn, is_private))
			return SimpleNamespace(file_url=f"/files/{fname}")

		trailer = b"\xde\xad\xbe\xef" * 8
		with patch("frappe.utils.file_manager.save_file", side_effect=_fake_save):
			url_png = super_admin_api._save_tenant_brand_image(_data_url("PNG", "image/png", trailer=trailer), tenant, "company_logo")
			url_jpg = super_admin_api._save_tenant_brand_image(_data_url("JPEG", "image/jpeg", trailer=trailer), tenant, "company_logo")
			url_webp = super_admin_api._save_tenant_brand_image(_data_url("WEBP", "image/webp", trailer=trailer), tenant, "company_logo")
			url_ico = super_admin_api._save_platform_brand_image(_data_url("ICO", "image/x-icon", trailer=trailer), "favicon", "")

		self.assertTrue(url_png.endswith(".png"))
		self.assertTrue(url_jpg.endswith(".jpg"))
		self.assertTrue(url_webp.endswith(".webp"))
		self.assertTrue(url_ico.endswith(".ico"))
		self.assertEqual(len(saved_calls), 4)
		for fname, content, *_rest in saved_calls:
			self.assertNotIn(b"\xde\xad\xbe\xef", content, f"trailer leaked in {fname}")
			Image.open(io.BytesIO(content)).load()

	def test_brand_image_rejects_bad_base64_spoofed_mime_svg_html_and_oversized(self):
		tenant = SimpleNamespace(name="T-001")
		png_raw = base64.b64decode(_data_url("PNG", "image/png").split(",", 1)[1])
		oversized = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * (branding.MAX_BRANDING_BYTES + 10)).decode("ascii")
		dim_5000 = _data_url("PNG", "image/png", size=(5000, 5000))
		trailing_nl = _data_url("PNG", "image/png") + "\n"
		bad_cases = (
			("invalid_b64", "data:image/png;base64,!!!NOT_BASE64!!!"),
			("svg_data_url", "data:image/svg+xml;base64," + base64.b64encode(b"<svg></svg>").decode("ascii")),
			("svg_in_png", "data:image/png;base64," + base64.b64encode(b"<svg xmlns='x'></svg>").decode("ascii")),
			("html_in_png", "data:image/png;base64," + base64.b64encode(png_raw + b"<html><script>alert(1)</script></html>").decode("ascii")),
			("mime_spoof", "data:image/jpeg;base64," + base64.b64encode(png_raw).decode("ascii")),
			("malformed", "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\nBAD").decode("ascii")),
			("oversized", oversized),
			("dimensions_5000x5000", dim_5000),
		)
		with patch("frappe.utils.file_manager.save_file") as mock_save:
			for label, payload in bad_cases:
				with self.subTest(case=label):
					with self.assertRaises(frappe.ValidationError):
						super_admin_api._save_tenant_brand_image(payload, tenant, "company_logo")
					with self.assertRaises(frappe.ValidationError):
						super_admin_api._save_platform_brand_image(payload, "logo", "")
			# Trailing newline on an otherwise valid data URL is stripped cleanly or rejected;
			# assert raw unstripped helper rejects any trailing non-base64 control character.
			with self.assertRaises(frappe.ValidationError):
				super_admin_api._decode_and_sanitize_brand_image(trailing_nl, "logo")
			mock_save.assert_not_called()

	def test_brand_image_validates_existing_files_urls(self):
		tenant = SimpleNamespace(name="T-001")
		self.assertEqual(super_admin_api._save_tenant_brand_image("/files/logo.png", tenant, "company_logo"), "/files/logo.png")
		self.assertEqual(super_admin_api._save_platform_brand_image("/files/logo.png", "logo", "/files/logo.png"), "/files/logo.png")

		for bad in (
			"/files/../secret.png",
			"/files/%2e%2e/secret.png",
			"/files/evil.svg",
			"/files/logo.png?x=1",
			"/files/logo.ico",  # wrong kind for logo
			"https://evil.example/logo.png",
		):
			with self.subTest(bad_url=bad):
				with self.assertRaises(frappe.ValidationError):
					super_admin_api._save_tenant_brand_image(bad, tenant, "company_logo")
				with self.assertRaises(frappe.ValidationError):
					super_admin_api._save_platform_brand_image(bad, "logo", bad)

		# Platform helper rejects a /files/ URL different from current
		with self.assertRaises(frappe.ValidationError):
			super_admin_api._save_platform_brand_image("/files/other.png", "logo", "/files/current.png")

	# ------------------------------------------------------------------
	# 3. Backup API hardening
	# ------------------------------------------------------------------

	def test_backup_http_methods_enforced(self):
		self.assertIn("GET", frappe.allowed_http_methods_for_whitelisted_func[backup_api.get_backup_overview])
		self.assertNotIn("POST", frappe.allowed_http_methods_for_whitelisted_func[backup_api.get_backup_overview])
		self.assertIn("GET", frappe.allowed_http_methods_for_whitelisted_func[backup_api.download_backup])
		self.assertIn("POST", frappe.allowed_http_methods_for_whitelisted_func[backup_api.create_backup])
		self.assertNotIn("GET", frappe.allowed_http_methods_for_whitelisted_func[backup_api.create_backup])

	def test_backup_allowlist_denies_config_traversal_and_symlinks(self):
		valid_names = [
			"20261227_120000-site-database.sql.gz",
			"20261227_120000-site-database.sql",
			"20261227_120000-site-database-enc.sql.gz",
			"20261227_120000-site-partial-database.sql.gz",
			"20261227_120000-site-partial-database-enc.sql.gz",
			"20261227_120000-site-partial-database-mariadb-enc.sql.gz",
			"20261227_120000-site-files.tar",
			"20261227_120000-site-private-files.tar",
			"20261227_120000-site-files.tgz",
			"20261227_120000-site-private-files.tgz",
			"20261227_120000-site-files-enc.tar",
			"20261227_120000-site-private-files-enc.tar",
			"20261227_120000-site-files-enc.tgz",
			"20261227_120000-site-private-files-enc.tgz",
		]
		denied_names = [
			"20261227_120000-site-site_config_backup.json",
			"20261227_120000-site-site_config_backup-enc.json",
			"20261227_120000-site-database.sql.gz\n",
			"arbitrary.json",
			"../20261227_120000-site-database.sql.gz",
			"%2e%2e/20261227_120000-site-database.sql.gz",
			"notes.txt",
			"",
			"..\\20261227_120000-site-database.sql.gz",
			"not-timestamped-database.sql.gz",
		]

		with tempfile.TemporaryDirectory() as tmp:
			for fn in valid_names + ["20261227_120000-site-site_config_backup.json", "20261227_120000-site-site_config_backup-enc.json", "notes.txt"]:
				with open(os.path.join(tmp, fn), "wb") as f:
					f.write(b"dummy")

			env = {"wsgi.version": (1, 0), "REQUEST_METHOD": "GET", "SERVER_NAME": "localhost", "SERVER_PORT": "80", "wsgi.url_scheme": "http"}
			clean_local = SimpleNamespace(flags=SimpleNamespace(commit=False))
			clean_db = SimpleNamespace(transaction_writes=0)

			with (
				patch.object(backup_api, "require_super_admin"),
				patch.object(backup_api, "get_backup_path", return_value=tmp),
				patch.object(backup_api, "record_admin_audit") as mock_audit,
				patch.dict(frappe.__dict__, {"local": clean_local, "db": clean_db}),
				patch.object(backup_api.frappe, "request", SimpleNamespace(environ=env)),
			):
				overview = backup_api.get_backup_overview()
				self.assertEqual(sorted(b["filename"] for b in overview["backups"]), sorted(valid_names))

				for denied in denied_names:
					with self.subTest(denied=denied):
						with self.assertRaises(frappe.PermissionError):
							backup_api.download_backup(denied)

				for good_fn in (
					"20261227_120000-site-database.sql.gz",
					"20261227_120000-site-files.tgz",
					"20261227_120000-site-private-files-enc.tgz",
					"20261227_120000-site-partial-database-enc.sql.gz",
				):
					with self.subTest(download=good_fn):
						clean_local.flags.commit = False
						resp = backup_api.download_backup(good_fn)
						self.assertEqual(resp.status_code, 200)
						self.assertEqual(resp.mimetype, "application/octet-stream")
						self.assertIn("attachment", resp.headers.get("Content-Disposition", ""))
						self.assertTrue(resp.is_streamed)
						self.assertTrue(clean_local.flags.commit)
						resp.close()

				self.assertEqual(mock_audit.call_count, 4)

			# Dirty pre-existing transaction must NOT trigger flags.commit=True
			dirty_local = SimpleNamespace(flags=SimpleNamespace(commit=False))
			dirty_db = SimpleNamespace(transaction_writes=1)
			with (
				patch.object(backup_api, "require_super_admin"),
				patch.object(backup_api, "get_backup_path", return_value=tmp),
				patch.object(backup_api, "record_admin_audit"),
				patch.dict(frappe.__dict__, {"local": dirty_local, "db": dirty_db}),
				patch.object(backup_api.frappe, "request", SimpleNamespace(environ=env)),
			):
				resp = backup_api.download_backup("20261227_120000-site-database.sql.gz")
				self.assertFalse(dirty_local.flags.commit)
				resp.close()

	def test_create_backup_audits_success_and_rejects_invalid_flags(self):
		with tempfile.TemporaryDirectory() as tmp:
			db_p = os.path.join(tmp, "20261227_120000-site-database.sql.gz")
			pub_p = os.path.join(tmp, "20261227_120000-site-files.tgz")
			priv_p = os.path.join(tmp, "20261227_120000-site-private-files.tgz")
			for p in (db_p, pub_p, priv_p):
				with open(p, "wb") as f:
					f.write(b"ok")

			fake_backup = SimpleNamespace(
				backup_path_db=db_p,
				backup_path_files=pub_p,
				backup_path_private_files=priv_p,
				backup_path_conf=None,
			)
			with (
				patch.object(backup_api, "require_super_admin"),
				patch.object(backup_api, "new_backup", return_value=fake_backup) as mock_nb,
				patch.object(backup_api, "record_admin_audit") as mock_audit,
			):
				for bad_kwargs in (
					{"include_files": 2},
					{"include_config": "yes"},
					{"compress": -1},
					{"compress": "1.0"},
				):
					with self.subTest(bad_kwargs=bad_kwargs):
						with self.assertRaises(frappe.ValidationError):
							backup_api.create_backup(**bad_kwargs)
				mock_nb.assert_not_called()
				mock_audit.assert_not_called()

				res = backup_api.create_backup(include_files=1, include_config=0, compress=1)
				self.assertTrue(res["success"])
				self.assertEqual(len(res["components"]), 3)
				mock_audit.assert_called_once()
				args, kwargs = mock_audit.call_args
				self.assertEqual(args[0], "Backups")
				self.assertEqual(args[1], "Backup Created")
				self.assertNotIn("password", str(args).lower())

	def test_backup_download_rejects_symlink(self):
		with tempfile.TemporaryDirectory() as tmp:
			link_path = os.path.join(tmp, "20261227_120000-site-database.sql.gz")
			with (
				patch.object(backup_api, "require_super_admin"),
				patch.object(backup_api, "get_backup_path", return_value=tmp),
				patch("os.path.islink", side_effect=lambda p: p == link_path),
			):
				with self.assertRaises(frappe.PermissionError):
					backup_api.download_backup("20261227_120000-site-database.sql.gz")

	# ------------------------------------------------------------------
	# 4. Usage API hardening
	# ------------------------------------------------------------------

	def test_usage_http_methods_enforced(self):
		self.assertIn("GET", frappe.allowed_http_methods_for_whitelisted_func[usage_api.get_usage_overview])
		self.assertIn("POST", frappe.allowed_http_methods_for_whitelisted_func[usage_api.save_platform_limits])
		self.assertNotIn("GET", frappe.allowed_http_methods_for_whitelisted_func[usage_api.save_platform_limits])

	def test_usage_save_platform_limits_rejects_invalid_numbers_and_audits_valid(self):
		fake_disk = SimpleNamespace(total=10 * (1024 ** 3), used=1 * (1024 ** 3), free=9 * (1024 ** 3))
		fake_db = SimpleNamespace(set_default=MagicMock())
		with (
			patch.object(usage_api, "require_super_admin"),
			patch.object(usage_api, "get_site_path", return_value="/tmp"),
			patch("shutil.disk_usage", return_value=fake_disk),
			patch.dict(frappe.__dict__, {"db": fake_db}),
			patch.object(usage_api, "record_admin_audit") as mock_audit,
		):
			for bad_u, bad_s in (
				(-1, 5),
				("-1", 5),
				(1.5, 5),
				(True, 5),
				("abc", 5),
				("1e5", 5),
				("10", float("nan")),
				("10", float("inf")),
				("10", float("-inf")),
				("10", "NaN"),
				("10", "Infinity"),
				("10", "1e5"),
				("10", "abc"),
				("10", "-0.5"),
				("10", -0.5),
				("10", True),
				("10", 11.0),  # over physical capacity
			):
				with self.subTest(user_limit=bad_u, storage_gb=bad_s):
					with self.assertRaises(frappe.ValidationError):
						usage_api.save_platform_limits(bad_u, bad_s)
			fake_db.set_default.assert_not_called()
			mock_audit.assert_not_called()

			# Boundary values: zero & exact disk capacity
			for ok_u, ok_s, exp_u, exp_s in (
				(0, 0, "0", "0.0"),
				("0", "0.0", "0", "0.0"),
				("25", 10.0, "25", "10.0"),
				("25", "5.5", "25", "5.5"),
			):
				with self.subTest(ok_u=ok_u, ok_s=ok_s):
					fake_db.set_default.reset_mock()
					mock_audit.reset_mock()
					res = usage_api.save_platform_limits(ok_u, ok_s)
					self.assertTrue(res["success"])
					fake_db.set_default.assert_any_call("netryx_platform_max_users", exp_u)
					fake_db.set_default.assert_any_call("netryx_platform_max_storage_gb", exp_s)
					mock_audit.assert_called_once()


if __name__ == "__main__":
	unittest.main()
