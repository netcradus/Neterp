import json

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

from netryx.customization.schema import get_form_entry
from netryx.customization.validator import _check_plain_text

UNIQUE_INDEX_NAME = "uniq_ncv_ref_version"

IMMUTABLE_VERSION_FIELDS = (
	"reference_doctype",
	"form_customization",
	"version_number",
	"previous_snapshot",
	"new_snapshot",
	"changed_by",
	"changed_on",
	"change_summary",
)
ALLOWED_STATUS_TRANSITIONS = {
	"Pending": {"Active", "Failed", "Restored", "RECOVERY_REQUIRED"},
	"Active": {"Superseded"},
	"Restored": {"Superseded"},
	"Superseded": set(),
	"Failed": set(),
	"RECOVERY_REQUIRED": set(),
}
ACTIVE_STATUSES = ("Active", "Restored")


def on_doctype_update() -> None:
	"""Ensure database-level uniqueness on (reference_doctype, version_number)."""
	frappe.db.add_unique(
		"Netryx Customization Version",
		("reference_doctype", "version_number"),
		constraint_name=UNIQUE_INDEX_NAME,
	)


def _validate_snapshot_json(raw: str | None, label: str, *, required: bool) -> None:
	if raw is None or raw == "":
		if required:
			frappe.throw(_("{0} is required.").format(label), frappe.ValidationError)
		return
	try:
		parsed = json.loads(raw)
	except (TypeError, ValueError):
		frappe.throw(_("{0} must be valid JSON.").format(label), frappe.ValidationError)
	if not isinstance(parsed, dict):
		frappe.throw(_("{0} must be a JSON object.").format(label), frappe.ValidationError)


def _norm_compare_value(fieldname: str, value) -> str:
	if fieldname == "version_number":
		return str(int(value or 0))
	return str(value or "")


class NetryxCustomizationVersion(Document):
	def set_user_and_timestamp(self) -> None:
		super().set_user_and_timestamp()
		# Run before _validate_links() on insert so callers can neither spoof
		# changed_by nor probe User existence via LinkValidationError.
		if self.is_new():
			self.changed_by = frappe.session.user or "Administrator"
			self.changed_on = now_datetime()

	def validate(self) -> None:
		entry = get_form_entry(self.reference_doctype)

		# Always validate parent Form Customization link & matching reference_doctype.
		if not self.form_customization or not frappe.db.exists("Netryx Form Customization", self.form_customization):
			frappe.throw(
				_("A valid Netryx Form Customization reference is required."),
				frappe.ValidationError,
			)
		parent_ref = frappe.db.get_value(
			"Netryx Form Customization",
			self.form_customization,
			"reference_doctype",
		)
		if parent_ref != entry.doctype:
			frappe.throw(
				_("form_customization '{0}' belongs to '{1}', not '{2}'.").format(
					self.form_customization, parent_ref, entry.doctype
				),
				frappe.ValidationError,
			)

		# Validate change_summary as plain text.
		self.change_summary = _check_plain_text(self.change_summary or "", "change_summary", 500)
		if not self.change_summary:
			frappe.throw(_("change_summary is required."), frappe.ValidationError)

		if isinstance(self.version_number, bool) or int(self.version_number or 0) < 1:
			frappe.throw(_("version_number must be an integer >= 1."), frappe.ValidationError)
		self.version_number = int(self.version_number)

		_validate_snapshot_json(self.previous_snapshot, "previous_snapshot", required=False)
		_validate_snapshot_json(self.new_snapshot, "new_snapshot", required=True)

		if self.is_new():
			# Server controls audit identity & timestamp unconditionally on insert.
			self.changed_by = frappe.session.user or "Administrator"
			self.changed_on = now_datetime()

			# Every new version must begin as Pending (never prematurely Active).
			if self.status != "Pending":
				frappe.throw(
					_("New customization versions must start with status 'Pending', got '{0}'.").format(
						self.status
					),
					frappe.ValidationError,
				)

			# Reject duplicate (reference_doctype, version_number).
			duplicate = frappe.db.exists(
				self.doctype,
				{"reference_doctype": entry.doctype, "version_number": self.version_number},
			)
			if duplicate:
				frappe.throw(
					_("Version {0} already exists for '{1}'.").format(self.version_number, entry.doctype),
					frappe.DuplicateEntryError,
				)

			# Enforce strictly monotonic version numbers per reference_doctype.
			res = frappe.db.sql(
				"SELECT COALESCE(MAX(version_number), 0) FROM `tabNetryx Customization Version` WHERE reference_doctype=%s",
				(entry.doctype,),
			)
			max_version = int(res[0][0] or 0) if res else 0
			expected_next = max_version + 1
			if self.version_number != expected_next:
				frappe.throw(
					_("Version numbers must increase monotonically: expected {0} for '{1}', got {2}.").format(
						expected_next, entry.doctype, self.version_number
					),
					frappe.ValidationError,
				)
			return

		before = self.get_doc_before_save()
		if not before:
			frappe.throw(_("Customization version records are immutable."), frappe.PermissionError)
		for fieldname in IMMUTABLE_VERSION_FIELDS:
			if _norm_compare_value(fieldname, before.get(fieldname)) != _norm_compare_value(
				fieldname, self.get(fieldname)
			):
				frappe.throw(
					_("Customization version field '{0}' is immutable and cannot be modified.").format(
						fieldname
					),
					frappe.PermissionError,
				)

		if before.status != self.status:
			allowed = ALLOWED_STATUS_TRANSITIONS.get(before.status, set())
			if self.status not in allowed:
				frappe.throw(
					_("Invalid version status transition: '{0}' -> '{1}'.").format(before.status, self.status),
					frappe.ValidationError,
				)
			if self.status in ACTIVE_STATUSES:
				other_active = frappe.db.get_value(
					self.doctype,
					{
						"reference_doctype": entry.doctype,
						"status": ["in", list(ACTIVE_STATUSES)],
						"name": ["!=", self.name],
					},
					"name",
				)
				if other_active:
					frappe.throw(
						_(
							"Only one Active/Restored version is allowed for '{0}'. "
							"Supersede '{1}' first."
						).format(entry.doctype, other_active),
						frappe.ValidationError,
					)

	def on_trash(self) -> None:
		frappe.throw(
			_("Customization version history records are immutable and cannot be deleted."),
			frappe.PermissionError,
		)
