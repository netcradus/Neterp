"""Shared constants for the Tenant Admin module."""

ROLE_TENANT_ADMIN = "Tenant Admin"
ROLE_TENANT_STAFF = "Tenant Staff"

TENANT_ROLES = (ROLE_TENANT_ADMIN, ROLE_TENANT_STAFF)

# The only roles a Tenant Admin may give to a user.
ASSIGNABLE_ROLES = TENANT_ROLES

# Users holding any of these roles belong to the platform (or are built-in)
# and can never be listed, edited or disabled through the Tenant Admin APIs.
PROTECTED_ROLES = frozenset(
	{
		"Administrator",
		"System Manager",
		"Netryx Super Admin",
		"Script Manager",
		"Workspace Manager",
	}
)
PROTECTED_USERS = frozenset({"Administrator", "Guest"})

TENANT_HOME_PAGE = "tenant"

PROFILE_DOCTYPE = "Netryx Tenant Profile"
ENTITLEMENT_DOCTYPE = "Netryx Tenant Entitlement"
MODULE_ACCESS_DOCTYPE = "Netryx User Module Access"

# Modules (panels) a tenant user can be given. Keys match the panel names used
# by the existing Netryx interface so both screens speak the same language.
# ``doctype`` is checked on the current site; a module whose DocType is not
# installed is shown as unavailable instead of linking to a broken page.
MODULES: dict[str, dict] = {
	"Dashboard": {"route": "/tenant#overview", "doctype": None},
	"Chat": {"route": "/desk/chatroom", "doctype": "ChatRoom"},
	"Email": {"route": "/desk/communication", "doctype": "Communication"},
	"Calendar": {"route": "/desk/event/view/calendar", "doctype": "Event"},
	"To Do": {"route": "/desk/todo", "doctype": "ToDo"},
	"Kanban Board": {"route": "/desk/kanban-board", "doctype": "Kanban Board"},
	"Task": {"route": "/desk/task", "doctype": "Task"},
	"Event": {"route": "/desk/event", "doctype": "Event"},
	"Files": {"route": "/desk/file", "doctype": "File"},
	"Workflow & Approvals": {"route": "/tenant#workflows", "doctype": "Workflow Action"},
	"Reports": {"route": "/tenant#reports", "doctype": None},
}

# Modules every new user gets when the admin does not choose any.
DEFAULT_MODULES = ("Dashboard", "To Do", "Calendar", "Files")

ALLOWED_DATE_FORMATS = ("dd-mm-yyyy", "dd/mm/yyyy", "dd.mm.yyyy", "mm-dd-yyyy", "mm/dd/yyyy", "yyyy-mm-dd")

# Branding uploads. SVG is deliberately excluded: it can carry script and is
# served from the same origin as the application.
ALLOWED_IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp")
ALLOWED_FAVICON_EXTENSIONS = (".png", ".ico")
MAX_BRANDING_FILE_BYTES = 2 * 1024 * 1024

MAX_PAGE_LENGTH = 100
