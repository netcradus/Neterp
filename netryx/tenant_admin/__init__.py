"""Netryx Tenant Admin backend.

Tenancy model (see docs in README section of this package):
every tenant is its own Frappe site, so the tenant is always the site that
served the request (``frappe.local.site``). No API in this package accepts a
tenant identifier from the browser.
"""
