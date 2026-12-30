import frappe
from frappe.model.document import Document


class NetryxTenant(Document):

    def validate(self):
        self.validate_tenant_name()
        self.validate_subdomain()
        self.validate_admin_email()
        self.validate_limits()
        self.validate_plan()

    def validate_tenant_name(self):
        if not self.tenant_name or not self.tenant_name.strip():
            frappe.throw("Tenant name is required.")

        self.tenant_name = self.tenant_name.strip()

    def validate_subdomain(self):
        if not self.subdomain:
            frappe.throw("Subdomain is required.")

        self.subdomain = self.subdomain.strip().lower()

        allowed = "abcdefghijklmnopqrstuvwxyz0123456789-"

        if (
            len(self.subdomain) > 63
            or self.subdomain[0] == "-"
            or self.subdomain[-1] == "-"
            or any(char not in allowed for char in self.subdomain)
        ):
            frappe.throw(
                "Invalid subdomain. Use lowercase letters, numbers and internal hyphens only."
            )

        existing = frappe.get_all(
            "Netryx Tenant",
            filters={"subdomain": self.subdomain},
            fields=["name"],
            limit=2
        )

        if any(row.name != self.name for row in existing):
            frappe.throw("This subdomain is already assigned to another tenant.")

    def validate_admin_email(self):
        if not self.admin_email:
            frappe.throw("Administrator email is required.")

        self.admin_email = self.admin_email.strip().lower()

        if (
            self.admin_email.count("@") != 1
            or any(char.isspace() for char in self.admin_email)
        ):
            frappe.throw("Please enter a valid administrator email address.")

        local, domain = self.admin_email.split("@")

        if (
            not local
            or "." not in domain
            or domain.startswith(".")
            or domain.endswith(".")
        ):
            frappe.throw("Please enter a valid administrator email address.")

    def validate_limits(self):
        if (self.user_limit or 0) < 0:
            frappe.throw("User limit cannot be negative.")

        if (self.active_users or 0) < 0:
            frappe.throw("Active users cannot be negative.")

        if (self.storage_limit_gb or 0) < 0:
            frappe.throw("Storage limit cannot be negative.")

        if (self.used_storage_gb or 0) < 0:
            frappe.throw("Used storage cannot be negative.")

        if (self.active_users or 0) > (self.user_limit or 0):
            frappe.throw("Active users cannot exceed the tenant user limit.")

        if (self.used_storage_gb or 0) > (self.storage_limit_gb or 0):
            frappe.throw("Used storage cannot exceed the tenant storage limit.")

    def validate_plan(self):
        if not self.plan:
            frappe.throw("A Netryx Plan must be selected.")

        plan = frappe.get_doc("Netryx Plan", self.plan)

        if not plan.enabled:
            frappe.throw("The selected Netryx Plan is disabled.")

        enabled_sectors = sum(
            1 for sector in self.sectors if sector.enabled
        )

        if enabled_sectors > (plan.sector_limit or 0):
            frappe.throw("Enabled sectors exceed the selected plan sector limit.")
