import frappe
from frappe.model.document import Document


class NetryxTenantSector(Document):

    def validate(self):
        self.validate_sector_name()

    def validate_sector_name(self):
        if not self.sector_name or not self.sector_name.strip():
            frappe.throw("Sector name is required.")

        self.sector_name = self.sector_name.strip()
