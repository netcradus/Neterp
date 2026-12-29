"""Focused safety tests for Phase 4B master references and deactivation."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import frappe

from netryx.netryx.doctype.netryx_item_group.netryx_item_group import NetryxItemGroup
from netryx.netryx.doctype.netryx_item.netryx_item import NetryxItem
from netryx.netryx.doctype.netryx_item_price.netryx_item_price import NetryxItemPrice
from netryx.netryx.doctype.netryx_price_list.netryx_price_list import NetryxPriceList
from netryx.netryx.doctype.netryx_uom.netryx_uom import NetryxUOM


def _throw(message, exc_type=frappe.ValidationError, **_kwargs):
	raise exc_type(message)


class TestPhase4BReferenceIntegrity(unittest.TestCase):
	def setUp(self):
		self.throw_patch = patch.object(frappe, "throw", side_effect=_throw)
		self.throw_patch.start()
		self.addCleanup(self.throw_patch.stop)
		for module_name in (
			"netryx.netryx.doctype.netryx_item_group.netryx_item_group",
			"netryx.netryx.doctype.netryx_item.netryx_item",
			"netryx.netryx.doctype.netryx_item_price.netryx_item_price",
			"netryx.netryx.doctype.netryx_price_list.netryx_price_list",
			"netryx.netryx.doctype.netryx_uom.netryx_uom",
		):
			translator = patch(f"{module_name}._", side_effect=lambda message, *_a, **_k: message)
			translator.start()
			self.addCleanup(translator.stop)

	def _db(self, *, exists=None, values=None, tables=(), sql_handler=None):
		exists = exists or {}
		values = values or {}
		def fake_get_value(doctype, name, field=None, **_kw):
			if isinstance(name, dict):
				return None
			value = values.get((doctype, name, tuple(field) if isinstance(field, list) else field))
			if _kw.get("as_dict") and isinstance(value, dict):
				return SimpleNamespace(**value)
			return value

		return SimpleNamespace(
			exists=lambda doctype, name=None: exists.get((doctype, name), False),
			get_value=fake_get_value,
			table_exists=lambda doctype: doctype in tables,
			sql=sql_handler or (lambda *_args, **_kwargs: []),
		)

	def test_referenced_uom_cannot_be_deactivated(self):
		doc = NetryxUOM.__new__(NetryxUOM)
		doc.name, doc.uom_name, doc.abbreviation = "UOM-1", "Kilogram", "KG"
		doc.description, doc.must_be_whole_number, doc.quantity_precision, doc.is_active = "", 0, 3, 0
		doc.is_new = lambda: False
		doc.get_doc_before_save = lambda: SimpleNamespace(
			uom_name="Kilogram", abbreviation="KG", must_be_whole_number=0, quantity_precision=3, is_active=1
		)
		db = self._db(
			tables={"Netryx Item"}, sql_handler=lambda query, *_args: [("ITEM-1", "KG-1")] if "tabNetryx Item`" in query else []
		)
		with patch.object(frappe, "db", db), patch.object(
			frappe, "get_all", return_value=[{"name": "ITEM-1", "item_code": "KG-1", "uom": " kg "}]
		):
			with self.assertRaisesRegex(frappe.ValidationError, "Item 'KG-1' uses it"):
				doc.validate()

	def test_uom_precision_update_is_blocked_while_item_depends_on_it(self):
		doc = NetryxUOM.__new__(NetryxUOM)
		doc.name, doc.uom_name, doc.abbreviation = "UOM-1", "Kilogram", "KG"
		doc.description, doc.must_be_whole_number, doc.quantity_precision, doc.is_active = "", 0, 4, 1
		doc.is_new = lambda: False
		doc.get_doc_before_save = lambda: SimpleNamespace(
			uom_name="Kilogram", abbreviation="KG", must_be_whole_number=0, quantity_precision=3, is_active=1
		)
		db = self._db(
			tables={"Netryx Item"}, sql_handler=lambda query, *_args: [("ITEM-1", "IT-1")] if "tabNetryx Item`" in query else []
		)
		with patch.object(frappe, "db", db), patch.object(
			frappe, "get_all", return_value=[{"name": "ITEM-1", "uom": "Kilogram"}]
		):
			with self.assertRaisesRegex(frappe.ValidationError, "identity or precision"):
				doc.validate()

	def test_uom_deactivation_keeps_precision_override_for_legacy_history(self):
		doc = NetryxUOM.__new__(NetryxUOM)
		doc.uom_name, doc.abbreviation = "Kilogram", "KG"
		doc.must_be_whole_number, doc.quantity_precision, doc.is_active = 0, 3, 0
		doc.is_new = lambda: False
		doc.get_doc_before_save = lambda: SimpleNamespace(uom_name="Kilogram", abbreviation="KG")
		with patch.object(frappe, "db", SimpleNamespace()), patch.object(
			frappe, "local", SimpleNamespace(db=object())
		), patch(
			"netryx.netryx.doctype.netryx_uom.netryx_uom.sync_uom_override"
		) as sync:
			doc.on_update()
		self.assertEqual(sync.call_count, 2)
		sync.assert_any_call(
			"Kilogram", must_be_whole_number=False, precision=3, remove=False, previous_uom_label="Kilogram"
		)
		sync.assert_any_call(
			"KG", must_be_whole_number=False, precision=3, remove=False, previous_uom_label="KG"
		)

	def test_item_group_with_item_reference_cannot_be_deactivated(self):
		doc = NetryxItemGroup.__new__(NetryxItemGroup)
		doc.name, doc.group_name, doc.group_code = "GRP-1", "Raw Materials", "RAW"
		doc.parent_group, doc.description, doc.is_active = None, "", 0
		doc.is_new = lambda: False
		doc.get_doc_before_save = lambda: SimpleNamespace(is_active=1)
		def sql_handler(query, *_args):
			if "tabDocType`" in query:
				return [("Netryx Item Group",)]
			if "tabNetryx Item Group`" in query:
				return [("GRP-1", "Raw Materials", "RAW", 1, None)]
			if "tabNetryx Item`" in query:
				return [("ITEM-1", "RM-1")]
			return []
		db = self._db(tables={"Netryx Item"}, sql_handler=sql_handler)
		with patch.object(frappe, "db", db):
			with self.assertRaisesRegex(frappe.ValidationError, "Item 'RM-1' references it"):
				doc.validate()

	def test_parent_group_with_child_cannot_be_deactivated(self):
		doc = NetryxItemGroup.__new__(NetryxItemGroup)
		doc.name, doc.group_name, doc.group_code = "GRP-1", "Parent", "P"
		doc.parent_group, doc.description, doc.is_active = None, "", 0
		doc.is_new = lambda: False
		doc.get_doc_before_save = lambda: SimpleNamespace(is_active=1)
		def sql_handler(query, *_args):
			if "tabDocType`" in query:
				return [("Netryx Item Group",)]
			if "ORDER BY name FOR UPDATE" in query:
				return [("GRP-1", "Parent", "P", 1, None), ("GRP-2", "Child", "C", 1, "GRP-1")]
			return []
		db = self._db(sql_handler=sql_handler)
		with patch.object(frappe, "db", db):
			with self.assertRaisesRegex(frappe.ValidationError, "child group 'GRP-2'"):
				doc.validate()

	def test_item_cannot_be_assigned_an_inactive_uom(self):
		doc = NetryxItem.__new__(NetryxItem)
		doc.uom, doc.item_group = "KG", ""
		doc.is_new = lambda: True
		db = SimpleNamespace(
			sql=lambda query, _params=None: [("UOM-1", 0)] if "tabNetryx UOM" in query else [],
			table_exists=lambda doctype: doctype == "Netryx UOM",
		)
		with patch.object(frappe, "db", db):
			with self.assertRaisesRegex(frappe.ValidationError, "inactive UOM"):
				doc._lock_master_references()

	def _item_price_doc(
		self,
		*,
		item_status="Active",
		list_active=1,
		previous=None,
		is_active=1,
		item="ITEM-1",
		price_list="PL-1",
		currency="USD",
		pl_currency="USD",
		siblings=(),
		sql_log=None,
	):
		doc = NetryxItemPrice.__new__(NetryxItemPrice)
		for key, value in {
			"name": "IP-1", "item": item, "price_list": price_list, "price": 12.5,
			"currency": currency, "valid_from": None, "valid_to": None, "is_active": is_active,
		}.items():
			setattr(doc, key, value)
		doc.is_new = lambda: previous is None
		doc.get_doc_before_save = lambda: previous

		def source_lock(query, params=None):
			if sql_log is not None:
				sql_log.append((query, params))
			if "FROM `tabNetryx Item`" in query:
				return [(item_status,)]
			if "FROM `tabNetryx Price List`" in query:
				return [(pl_currency, list_active, "Retail")]
			if "FROM `tabNetryx Item Price` WHERE name=%s FOR UPDATE" in query:
				return [(previous.item, previous.price_list, previous.is_active)] if previous else []
			if "FROM `tabNetryx Item Price` WHERE item=%s AND price_list=%s" in query:
				return list(siblings)
			return []

		# Intentionally leave frappe.db.exists/get_value empty so tests prove locked SQL is authoritative.
		db = self._db(sql_handler=source_lock)
		return doc, db

	def test_inactive_item_cannot_receive_new_active_price(self):
		doc, db = self._item_price_doc(item_status="Inactive")
		with patch.object(frappe, "db", db):
			with self.assertRaisesRegex(frappe.ValidationError, "inactive Item"):
				doc.validate()

	def test_inactive_price_list_cannot_receive_new_active_price(self):
		doc, db = self._item_price_doc(list_active=0)
		with patch.object(frappe, "db", db):
			with self.assertRaisesRegex(frappe.ValidationError, "inactive Price List"):
				doc.validate()

	def test_dependent_price_list_cannot_be_deactivated(self):
		doc = NetryxPriceList.__new__(NetryxPriceList)
		doc.name, doc.price_list_name, doc.price_list_code = "PL-1", "Retail", "RET"
		doc.classification, doc.description, doc.is_active, doc.currency = "Selling", "", 0, "USD"
		doc.is_new = lambda: False
		doc.get_doc_before_save = lambda: SimpleNamespace(is_active=1, currency="USD")
		def pl_sql(query, *_args):
			if "tabNetryx Price List`" in query:
				return [("PL-1",)]
			if "tabNetryx Item Price`" in query:
				return [("IP-1",)]
			return []
		db = self._db(tables={"Netryx Item Price"}, sql_handler=pl_sql)
		with patch.object(frappe, "db", db), patch(
			"netryx.netryx.doctype.netryx_price_list.netryx_price_list.validate_currency_code", return_value="USD"
		), patch(
			"netryx.netryx.doctype.netryx_price_list.netryx_price_list.assert_case_insensitive_unique"
		):
			with self.assertRaisesRegex(frappe.ValidationError, "Item Price 'IP-1' depends on it"):
				doc.validate()

	def test_price_list_deactivation_does_not_fallback_to_stale_get_value(self):
		doc = NetryxPriceList.__new__(NetryxPriceList)
		doc.name, doc.price_list_name, doc.price_list_code = "PL-1", "Retail", "RET"
		doc.classification, doc.description, doc.is_active, doc.currency = "Selling", "", 0, "USD"
		doc.is_new = lambda: False
		doc.get_doc_before_save = lambda: SimpleNamespace(is_active=1, currency="USD")
		db = self._db(tables={"Netryx Item Price"}, sql_handler=lambda *_args: [])
		# Even if stale get_value would return a row, empty FOR UPDATE snapshot is authoritative.
		db.get_value = lambda *_a, **_kw: "STALE-IP"
		with patch.object(frappe, "db", db), patch(
			"netryx.netryx.doctype.netryx_price_list.netryx_price_list.validate_currency_code", return_value="USD"
		), patch(
			"netryx.netryx.doctype.netryx_price_list.netryx_price_list.assert_case_insensitive_unique"
		):
			doc.validate()

	def test_active_item_price_update_rejected_when_item_is_inactive(self):
		previous = SimpleNamespace(is_active=1, item="ITEM-1", price_list="PL-1")
		doc, db = self._item_price_doc(item_status="Inactive", previous=previous)
		with patch.object(frappe, "db", db), patch(
			"netryx.netryx.doctype.netryx_item_price.netryx_item_price.validate_currency_code", return_value="USD"
		):
			with self.assertRaisesRegex(frappe.ValidationError, "inactive Item"):
				doc.validate()

	def test_active_item_price_update_rejected_when_price_list_is_inactive(self):
		previous = SimpleNamespace(is_active=1, item="ITEM-1", price_list="PL-1")
		doc, db = self._item_price_doc(list_active=0, previous=previous)
		with patch.object(frappe, "db", db):
			with self.assertRaisesRegex(frappe.ValidationError, "inactive Price List"):
				doc.validate()

	def test_reactivation_rejected_when_linked_item_is_inactive(self):
		previous = SimpleNamespace(is_active=0, item="ITEM-1", price_list="PL-1")
		doc, db = self._item_price_doc(item_status="Inactive", previous=previous, is_active=1)
		with patch.object(frappe, "db", db):
			with self.assertRaisesRegex(frappe.ValidationError, "inactive Item"):
				doc.validate()

	def test_inactive_item_price_rejects_source_link_change_to_inactive_item(self):
		previous = SimpleNamespace(is_active=0, item="ITEM-OLD", price_list="PL-OLD")
		doc, db = self._item_price_doc(
			item="ITEM-NEW",
			price_list="PL-OLD",
			item_status="Inactive",
			list_active=0,
			previous=previous,
			is_active=0,
		)
		with patch.object(frappe, "db", db):
			with self.assertRaisesRegex(frappe.ValidationError, "inactive Item"):
				doc.validate()

	def test_inactive_item_price_rejects_source_link_change_to_inactive_price_list(self):
		previous = SimpleNamespace(is_active=0, item="ITEM-OLD", price_list="PL-OLD")
		doc, db = self._item_price_doc(
			item="ITEM-OLD",
			price_list="PL-NEW",
			item_status="Inactive",
			list_active=0,
			previous=previous,
			is_active=0,
		)
		with patch.object(frappe, "db", db):
			with self.assertRaisesRegex(frappe.ValidationError, "inactive Price List"):
				doc.validate()

	def test_new_inactive_item_price_requires_active_sources(self):
		doc, db = self._item_price_doc(item_status="Inactive", list_active=1, previous=None, is_active=0)
		with patch.object(frappe, "db", db):
			with self.assertRaisesRegex(frappe.ValidationError, "inactive Item"):
				doc.validate()

		doc2, db2 = self._item_price_doc(item_status="Active", list_active=0, previous=None, is_active=0)
		with patch.object(frappe, "db", db2):
			with self.assertRaisesRegex(frappe.ValidationError, "inactive Price List"):
				doc2.validate()

	def test_item_price_locks_in_deadlock_free_order_and_checks_overlap_for_update(self):
		sql_log = []
		previous = SimpleNamespace(is_active=1, item="ITEM-1", price_list="PL-1")
		doc, db = self._item_price_doc(
			previous=previous,
			siblings=[("IP-2", None, None)],
			sql_log=sql_log,
		)
		with patch.object(frappe, "db", db), patch(
			"netryx.netryx.doctype.netryx_item_price.netryx_item_price.validate_currency_code", return_value="USD"
		):
			with self.assertRaisesRegex(frappe.ValidationError, "Overlapping active Item Price"):
				doc.validate()
		queries = [q for q, _p in sql_log]
		self.assertIn("FROM `tabNetryx Item`", queries[0])
		self.assertIn("FROM `tabNetryx Price List`", queries[1])
		self.assertIn("FROM `tabNetryx Item Price` WHERE name=%s FOR UPDATE", queries[2])
		self.assertIn("ORDER BY name FOR UPDATE", queries[3])

	def test_item_price_update_fails_when_deleted_concurrently(self):
		doc = NetryxItemPrice.__new__(NetryxItemPrice)
		doc.name, doc.item, doc.price_list, doc.price = "IP-GONE", "ITEM-1", "PL-1", 12.5
		doc.currency, doc.valid_from, doc.valid_to, doc.is_active = "USD", None, None, 1
		doc.is_new = lambda: False
		doc.get_doc_before_save = lambda: SimpleNamespace(is_active=1, item="ITEM-1", price_list="PL-1")

		def source_lock(query, *_args):
			if "FROM `tabNetryx Item`" in query:
				return [("Active",)]
			if "FROM `tabNetryx Price List`" in query:
				return [("USD", 1, "Retail")]
			if "FROM `tabNetryx Item Price` WHERE name=%s FOR UPDATE" in query:
				return []
			return []

		db = self._db(sql_handler=source_lock)
		with patch.object(frappe, "db", db):
			with self.assertRaisesRegex(frappe.DoesNotExistError, "no longer exists"):
				doc.validate()

	def test_valid_active_item_price_update_is_accepted(self):
		previous = SimpleNamespace(is_active=1, item="ITEM-1", price_list="PL-1")
		doc, db = self._item_price_doc(previous=previous)
		with patch.object(frappe, "db", db), patch(
			"netryx.netryx.doctype.netryx_item_price.netryx_item_price.validate_currency_code", return_value="USD"
		):
			doc.validate()
		self.assertEqual(doc.price, 12.5)
		self.assertEqual(doc.is_active, 1)

	def test_inactive_historical_price_remains_preserved_with_inactive_item(self):
		previous = SimpleNamespace(is_active=0, item="ITEM-1", price_list="PL-1")
		doc, db = self._item_price_doc(item_status="Inactive", list_active=0, previous=previous, is_active=0)
		with patch.object(frappe, "db", db), patch(
			"netryx.netryx.doctype.netryx_item_price.netryx_item_price.validate_currency_code", return_value="USD"
		):
			doc.validate()
		self.assertEqual(doc.item, "ITEM-1")
		self.assertEqual(doc.price_list, "PL-1")
		self.assertEqual(doc.price, 12.5)
		self.assertEqual(doc.is_active, 0)

	def test_group_saves_use_doctype_mutex_then_deterministic_row_lock_order(self):
		doc = NetryxItemGroup.__new__(NetryxItemGroup)
		doc.name, doc.group_name, doc.group_code = None, "Root Group", "ROOT"
		doc.parent_group, doc.description, doc.is_active = None, "", 1
		doc.is_new = lambda: True
		sql_calls = []
		def sql_handler(query, *_args):
			sql_calls.append(query)
			if "tabDocType`" in query:
				return [("Netryx Item Group",)]
			return []
		db = self._db(sql_handler=sql_handler)
		with patch.object(frappe, "db", db):
			doc.validate()
		self.assertEqual(
			sql_calls,
			[
				"SELECT name FROM `tabDocType` WHERE name=%s FOR UPDATE",
				"SELECT name, group_name, group_code, is_active, parent_group FROM `tabNetryx Item Group` ORDER BY name FOR UPDATE",
			],
		)

	def test_parent_group_validation_never_falls_back_to_stale_unlocked_reads(self):
		doc = NetryxItemGroup.__new__(NetryxItemGroup)
		doc.name, doc.group_name, doc.group_code = None, "Child", "CH"
		doc.parent_group, doc.description, doc.is_active = "MISSING-PARENT", "", 1
		doc.is_new = lambda: True
		def sql_handler(query, *_args):
			if "tabDocType`" in query:
				return [("Netryx Item Group",)]
			return []
		# Stale MVCC stubs claim parent exists and is active; locked snapshot is authoritative.
		db = self._db(
			exists={("Netryx Item Group", "MISSING-PARENT"): True},
			values={("Netryx Item Group", "MISSING-PARENT", "is_active"): 1},
			sql_handler=sql_handler,
		)
		with patch.object(frappe, "db", db):
			with self.assertRaisesRegex(frappe.ValidationError, "does not exist"):
				doc.validate()

	def test_parent_change_uses_locked_hierarchy_and_rejects_cycle(self):
		doc = NetryxItemGroup.__new__(NetryxItemGroup)
		doc.name, doc.group_name, doc.group_code = "GROUP-A", "A", "A"
		doc.parent_group, doc.description, doc.is_active = "GROUP-B", "", 1
		doc.is_new = lambda: False
		doc.get_doc_before_save = lambda: SimpleNamespace(is_active=1, parent_group="GROUP-C")
		rows = [
			("GROUP-A", "A", "A", 1, "GROUP-C"),
			("GROUP-B", "B", "B", 1, "GROUP-A"),
			("GROUP-C", "C", "C", 1, None),
		]
		def sql_handler(query, *_args):
			if "tabDocType`" in query:
				return [("Netryx Item Group",)]
			if "ORDER BY name FOR UPDATE" in query:
				return rows
			return []
		db = self._db(sql_handler=sql_handler)
		with patch.object(frappe, "db", db):
			with self.assertRaisesRegex(frappe.ValidationError, "Circular Item Group hierarchy"):
				doc.validate()

	def test_cycle_walk_rejects_missing_ancestor_from_locked_snapshot(self):
		doc = NetryxItemGroup.__new__(NetryxItemGroup)
		doc.name, doc.group_name, doc.group_code = "GROUP-A", "A", "A"
		doc.parent_group, doc.description, doc.is_active = "GROUP-B", "", 1
		doc.is_new = lambda: False
		rows = [
			("GROUP-A", "A", "A", 1, None),
			("GROUP-B", "B", "B", 1, "GONE-PARENT"),
		]
		def sql_handler(query, *_args):
			if "tabDocType`" in query:
				return [("Netryx Item Group",)]
			if "ORDER BY name FOR UPDATE" in query:
				return rows
			return []
		db = self._db(
			values={("Netryx Item Group", "GONE-PARENT", "parent_group"): None},
			sql_handler=sql_handler,
		)
		with patch.object(frappe, "db", db):
			with self.assertRaisesRegex(frappe.ValidationError, "GONE-PARENT.*does not exist"):
				doc.validate()

	def test_item_group_update_fails_when_deleted_concurrently(self):
		doc = NetryxItemGroup.__new__(NetryxItemGroup)
		doc.name, doc.group_name, doc.group_code = "GROUP-GONE", "Gone", "GONE"
		doc.parent_group, doc.description, doc.is_active = None, "", 1
		doc.is_new = lambda: False
		doc.get_doc_before_save = lambda: SimpleNamespace(is_active=1, parent_group=None)
		def sql_handler(query, *_args):
			if "tabDocType`" in query:
				return [("Netryx Item Group",)]
			return []
		db = self._db(sql_handler=sql_handler)
		with patch.object(frappe, "db", db):
			with self.assertRaisesRegex(frappe.DoesNotExistError, "no longer exists"):
				doc.validate()

	def test_item_group_rejects_duplicate_name_or_code_from_locked_snapshot(self):
		doc = NetryxItemGroup.__new__(NetryxItemGroup)
		doc.name, doc.group_name, doc.group_code = None, "electronics", "OTHER"
		doc.parent_group, doc.description, doc.is_active = None, "", 1
		doc.is_new = lambda: True
		rows = [("GROUP-1", "Electronics", "ELEC", 1, None)]
		def sql_handler(query, *_args):
			if "tabDocType`" in query:
				return [("Netryx Item Group",)]
			return rows
		db = self._db(sql_handler=sql_handler)
		with patch.object(frappe, "db", db):
			with self.assertRaisesRegex(frappe.DuplicateEntryError, "already in use"):
				doc.validate()

	def test_item_group_reactivation_under_inactive_parent_is_rejected(self):
		doc = NetryxItemGroup.__new__(NetryxItemGroup)
		doc.name, doc.group_name, doc.group_code = "GROUP-B", "B", "B"
		doc.parent_group, doc.description, doc.is_active = "GROUP-A", "", 1
		doc.is_new = lambda: False
		rows = [
			("GROUP-A", "A", "A", 0, None),
			("GROUP-B", "B", "B", 0, "GROUP-A"),
		]
		def sql_handler(query, *_args):
			if "tabDocType`" in query:
				return [("Netryx Item Group",)]
			return rows
		db = self._db(sql_handler=sql_handler)
		with patch.object(frappe, "db", db):
			with self.assertRaisesRegex(frappe.ValidationError, "inactive"):
				doc.validate()

	def test_parent_change_to_active_acyclic_group_succeeds(self):
		doc = NetryxItemGroup.__new__(NetryxItemGroup)
		doc.name, doc.group_name, doc.group_code = "GROUP-A", "A", "A"
		doc.parent_group, doc.description, doc.is_active = "GROUP-B", "", 1
		doc.is_new = lambda: False
		doc.get_doc_before_save = lambda: SimpleNamespace(is_active=1, parent_group="GROUP-C")
		rows = [
			("GROUP-A", "A", "A", 1, "GROUP-C"),
			("GROUP-B", "B", "B", 1, None),
			("GROUP-C", "C", "C", 1, None),
		]
		def sql_handler(query, *_args):
			if "tabDocType`" in query:
				return [("Netryx Item Group",)]
			if "ORDER BY name FOR UPDATE" in query:
				return rows
			return []
		db = self._db(sql_handler=sql_handler)
		with patch.object(frappe, "db", db):
			doc.validate()

	def test_item_group_delete_uses_global_lock_before_reference_check(self):
		doc = NetryxItemGroup.__new__(NetryxItemGroup)
		doc.name, doc.group_name, doc.group_code = "GROUP-A", "A", "A"
		queries = []
		def delete_locks(query, *_args):
			queries.append(query)
			if "tabDocType`" in query:
				return [("Netryx Item Group",)]
			if "ORDER BY name FOR UPDATE" in query:
				return [("GROUP-A", "A", "A", 1, None)]
			if "tabNetryx Item`" in query:
				return [("ITEM-1", "ITEM-A")]
			return []

		db = self._db(tables={"Netryx Item"}, sql_handler=delete_locks)
		with patch.object(frappe, "db", db):
			with self.assertRaisesRegex(frappe.LinkExistsError, "Item 'ITEM-A' references it"):
				doc.on_trash()
		self.assertIn("tabDocType`", queries[0])
		self.assertIn("ORDER BY name FOR UPDATE", queries[1])
		self.assertIn("tabNetryx Item`", queries[2])


if __name__ == "__main__":
	unittest.main()
