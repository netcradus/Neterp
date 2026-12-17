app_name = "netryx"
app_title = "Netryx"
app_publisher = "Netcradus"
app_description = "Intelligent Enterprise Platform"
app_email = "dev@netryx.local"
app_license = "mit"

# Send non-GET requests for this app's endpoints as native `application/json`
# bodies instead of form-encoded, per-key JSON-stringified values.
use_json_request_body = True

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "netryx",
# 		"logo": "/assets/netryx/logo.png",
# 		"title": "Netryx",
# 		"route": "/netryx",
# 		"has_permission": "netryx.api.permission.has_app_permission",
# 	}
# ]

# The dock, the rail down the left of the desk, is a document rather than a hook. Author it in
# Manage Dock on a developer-mode site and press Export to App, and it is written to
# `netryx/dock/netryx/netryx.json` for git to carry. An app that ships none has no
# rail: its sidebar gets a switcher in the header instead.
#
# A companion app, one that extends a host app rather than standing on its own, says so with
# `mount_on` on that same record, and its entries are appended to the host's rail. Mounting keeps
# the companion off the apps screen, so it takes precedence over any add_to_apps_screen above.

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
app_include_css = "/assets/netryx/css/netryx.css"
# app_include_js = "/assets/netryx/js/netryx.js"

# include js, css files in header of web template
web_include_css = "/assets/netryx/css/netryx.css"
# web_include_js = "/assets/netryx/js/netryx.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "netryx/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_kanban_js = {"doctype" : "public/js/doctype_kanban.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "netryx/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Setup Wizard
# ------------

# open a fresh site's setup in this app's own UI instead of the desk wizard.
# must be a non-desk route (not under /desk or /app); to customize setup within
# desk, use setup_wizard_stages / setup_wizard_complete instead.
# setup_wizard_url = "/netryx/setup"

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "netryx.utils.jinja_methods",
# 	"filters": "netryx.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "netryx.install.before_install"
# after_install = "netryx.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "netryx.uninstall.before_uninstall"
# after_uninstall = "netryx.uninstall.after_uninstall"

# Disable / Enable
# ----------------
# Called when this app is logically disabled or re-enabled on a site,
# without uninstalling it. Use this to hide/restore fields this app adds
# to other apps' doctypes.

# before_disable = "netryx.uninstall.before_disable"
# after_disable = "netryx.uninstall.after_disable"
# before_enable = "netryx.install.before_enable"
# after_enable = "netryx.install.after_enable"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "netryx.utils.before_app_install"
# after_app_install = "netryx.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "netryx.utils.before_app_uninstall"
# after_app_uninstall = "netryx.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "netryx.build.after_build"

# To hook into the build process of other apps
# The list of apps being built is passed as an argument

# after_app_build = "netryx.build.after_app_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "netryx.notifications.get_notification_config"

# Awesome Bar
# -----------
# Extra search results: list of dicts with label, description, route, index.
# route: ["List", "ToDo"], "/desk/docs/some/page", or "https://example.com"
# awesomebar_search = ["netryx.search.awesomebar_results"]

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"netryx.tasks.all"
# 	],
# 	"daily": [
# 		"netryx.tasks.daily"
# 	],
# 	"hourly": [
# 		"netryx.tasks.hourly"
# 	],
# 	"weekly": [
# 		"netryx.tasks.weekly"
# 	],
# 	"monthly": [
# 		"netryx.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "netryx.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "netryx.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "netryx.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "netryx.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["netryx.utils.before_request"]
# after_request = ["netryx.utils.after_request"]

# Job Events
# ----------
# before_job = ["netryx.utils.before_job"]
# after_job = ["netryx.utils.after_job"]

# after_file_upload = ["netryx.utils.after_file_upload"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"netryx.auth.validate"
# ]

# on_social_login = "netryx.auth.on_social_login"

# Automatically update python controller files with type annotations for this app.
export_python_type_annotations = True

# Require all whitelisted methods to have type annotations
require_type_annotated_api_methods = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []


add_to_apps_screen = [
    {
        "name": "netryx",
        "logo": "/assets/netryx/images/netryx-icon-512.png",
        "title": "Netryx",
        "route": "/netryx",
        "sequence_id": 0,
    }
]

# Tenant and Super Admin role-based routing
role_home_page = {
    "Netryx Super Admin": "/netryx",
    "Netryx Tenant Admin": "/tenant",
    "Netryx Tenant Staff": "/tenant",
    "Tenant Admin": "/tenant",
    "Tenant Staff": "/tenant",
}

# Required Netryx roles
fixtures = [
    {
        "dt": "Role",
        "filters": [
            [
                "name",
                "in",
                [
                    "Netryx Super Admin",
                    "Netryx Tenant Admin",
                    "Netryx Tenant Staff",
                    "Tenant Admin",
                    "Tenant Staff",
                ],
            ]
        ],
    }
]

# Tenant workflow and audit events
doc_events = {
    "*": {
        "validate": "netryx.workflow_engine.engine.on_document_validate",
        "before_submit": "netryx.workflow_engine.engine.on_document_before_submit",
        "on_cancel": "netryx.workflow_engine.engine.on_document_cancel",
        "on_trash": "netryx.workflow_engine.engine.on_document_trash",
    },
    "Comment": {
        "before_save": "netryx.tenant_api.audit.protect_audit_comment",
        "on_trash": "netryx.tenant_api.audit.protect_audit_comment",
    },
}

# Scheduled workflow escalation
scheduler_events = {
    "hourly": [
        "netryx.workflow_engine.engine.scheduled_escalation_check",
    ],
}
