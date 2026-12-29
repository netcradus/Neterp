import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from netryx.master_data.validators import assert_case_insensitive_unique, normalize_code, normalize_text

MAX_HIERARCHY_DEPTH = 64


class NetryxItemGroup(Document):
	def validate(self) -> None:
		self.group_name = normalize_text(self.group_name)
		self.group_code = normalize_code(self.group_code)
		self.parent_group = normalize_text(self.parent_group) or None
		self.description = (self.description or "").strip()
		self.is_active = 1 if cint(self.is_active if self.is_active is not None else 1) else 0
		self._lock_group_rows()
		prev = self._get_locked_previous_state()
		if prev and cint(prev.is_active) and not cint(self.is_active):
			self._assert_can_deactivate()

		if not self.group_name:
			frappe.throw(_("Group name is required."), frappe.ValidationError)
		if not self.group_code:
			frappe.throw(_("Group code is required."), frappe.ValidationError)

		if self._locked_snapshot_loaded:
			self._assert_unique_from_locked_snapshot("group_name", self.group_name, label="Item Group name")
			self._assert_unique_from_locked_snapshot("group_code", self.group_code, label="Item Group code")
		else:
			assert_case_insensitive_unique(
				"Netryx Item Group",
				"group_name",
				self.group_name,
				exclude_name=self.name,
				label="Item Group name",
			)
			assert_case_insensitive_unique(
				"Netryx Item Group",
				"group_code",
				self.group_code,
				exclude_name=self.name,
				label="Item Group code",
			)

		if self.parent_group:
			if self.name and self.parent_group == self.name:
				frappe.throw(_("An Item Group cannot be its own parent."), frappe.ValidationError)
			if self._locked_snapshot_loaded:
				parent = self._locked_group_rows.get(self.parent_group)
				if parent is None:
					frappe.throw(
						_("Parent Item Group '{0}' does not exist.").format(self.parent_group),
						frappe.ValidationError,
					)
				parent_active = parent["is_active"]
			else:
				if not frappe.db.exists("Netryx Item Group", self.parent_group):
					frappe.throw(
						_("Parent Item Group '{0}' does not exist.").format(self.parent_group),
						frappe.ValidationError,
					)
				parent_active = frappe.db.get_value(
					"Netryx Item Group", self.parent_group, "is_active"
				)
			needs_active_parent = (
				prev is None
				or prev.parent_group != self.parent_group
				or (bool(self.is_active) and not cint(prev.is_active))
			)
			if needs_active_parent and parent_active is not None and not cint(parent_active):
				frappe.throw(
					_("Parent Item Group '{0}' is inactive.").format(self.parent_group),
					frappe.ValidationError,
				)
			self._assert_no_cycle()

	def _lock_group_rows(self) -> None:
		"""Acquire a transaction-scoped database mutex and lock all group rows.

		1. Locks the ``tabDocType`` primary-key row for ``Netryx Item Group`` with
		   ``FOR UPDATE``. Unlike locking only existing child rows, this serializes
		   concurrent creates on an empty table as well as updates, reparents,
		   deactivations, and deletions, and automatically releases on COMMIT/ROLLBACK.
		2. Reads an authoritative current-read snapshot of all group rows with
		   ``ORDER BY name FOR UPDATE`` so validation never reads stale MVCC data.
		"""
		self._locked_group_rows = {}
		self._locked_snapshot_loaded = False
		db = getattr(frappe, "db", None)
		if not db or not callable(getattr(db, "sql", None)):
			return
		db.sql(
			"SELECT name FROM `tabDocType` WHERE name=%s FOR UPDATE",
			("Netryx Item Group",),
		)
		rows = db.sql(
			"SELECT name, group_name, group_code, is_active, parent_group "
			"FROM `tabNetryx Item Group` ORDER BY name FOR UPDATE"
		)
		self._locked_group_rows = {
			name: {
				"group_name": group_name,
				"group_code": group_code,
				"is_active": is_active,
				"parent_group": parent_group,
			}
			for name, group_name, group_code, is_active, parent_group in rows
		}
		self._locked_snapshot_loaded = True

	def _assert_unique_from_locked_snapshot(self, field: str, value: str, *, label: str) -> None:
		target = normalize_text(value).lower()
		if not target:
			return
		for row_name, row in self._locked_group_rows.items():
			if self.name and row_name == self.name:
				continue
			if normalize_text(row.get(field)).lower() == target:
				frappe.throw(
					_("{0} '{1}' is already in use ({2}).").format(label, value, row_name),
					frappe.DuplicateEntryError,
				)

	def _get_locked_previous_state(self):
		if self.is_new():
			return None
		if getattr(self, "_locked_snapshot_loaded", False):
			row = self._locked_group_rows.get(self.name)
			if row is None:
				frappe.throw(
					_("Item Group '{0}' no longer exists.").format(self.name),
					frappe.DoesNotExistError,
				)
			return frappe._dict(row)
		return self.get_doc_before_save()

	def _assert_no_cycle(self) -> None:
		visited = {self.name} if self.name else set()
		cursor = self.parent_group
		depth = 0
		use_snapshot = bool(getattr(self, "_locked_snapshot_loaded", False))
		while cursor:
			if cursor in visited:
				frappe.throw(
					_("Circular Item Group hierarchy detected involving '{0}'.").format(cursor),
					frappe.ValidationError,
				)
			visited.add(cursor)
			depth += 1
			if depth > MAX_HIERARCHY_DEPTH:
				frappe.throw(_("Item Group hierarchy exceeds maximum supported depth."), frappe.ValidationError)
			if use_snapshot:
				locked_row = self._locked_group_rows.get(cursor)
				if locked_row is None:
					frappe.throw(
						_("Parent Item Group '{0}' does not exist.").format(cursor),
						frappe.ValidationError,
					)
				cursor = locked_row["parent_group"]
			else:
				cursor = frappe.db.get_value("Netryx Item Group", cursor, "parent_group")

	def _find_child_group(self) -> str | None:
		if getattr(self, "_locked_snapshot_loaded", False):
			return next(
				(
					name
					for name, row in self._locked_group_rows.items()
					if name != self.name and row.get("parent_group") == self.name
				),
				None,
			)
		return frappe.db.get_value("Netryx Item Group", {"parent_group": self.name}, "name")

	def _assert_can_deactivate(self) -> None:
		child = self._find_child_group()
		if child:
			frappe.throw(
				_("Cannot deactivate Item Group '{0}' because child group '{1}' depends on it.").format(
					self.group_name, child
				),
				frappe.ValidationError,
			)
		self._assert_no_item_references("deactivate", frappe.ValidationError)

	def _assert_no_item_references(self, action: str, exc_type) -> None:
		if not frappe.db.table_exists("Netryx Item"):
			return
		match_keys = {
			normalize_text(self.group_name).lower(),
			normalize_text(self.group_code).lower(),
			normalize_text(self.name).lower(),
		}
		if callable(getattr(frappe.db, "sql", None)):
			match_values = sorted(match_keys)
			while len(match_values) < 3:
				match_values.append(match_values[-1])
			item_rows = frappe.db.sql(
				"SELECT name, item_code FROM `tabNetryx Item` "
				"WHERE LOWER(TRIM(item_group)) IN (%s, %s, %s) FOR UPDATE",
				tuple(match_values),
			)
		else:
			item_rows = [
				(item.get("name"), item.get("item_code"))
				for item in frappe.get_all(
					"Netryx Item", fields=["name", "item_code", "item_group"], limit_page_length=0
				)
				if normalize_text(item.get("item_group")).lower() in match_keys
			]
		if item_rows:
			item_name, item_code = item_rows[0]
			frappe.throw(
				_("Cannot {0} Item Group '{1}' because Item '{2}' references it.").format(
					action, self.group_name, item_code or item_name
				),
				exc_type,
			)

	def on_trash(self) -> None:
		self._lock_group_rows()
		child = self._find_child_group()
		if child:
			frappe.throw(
				_("Cannot delete Item Group '{0}' because child group '{1}' references it.").format(
					self.group_name, child
				),
				frappe.LinkExistsError,
			)
		self._assert_no_item_references("delete", frappe.LinkExistsError)
