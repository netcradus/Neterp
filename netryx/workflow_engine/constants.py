"""Static configuration for the Netryx workflow engine."""

DEFINITION_DOCTYPE = "Netryx Workflow Definition"
MATRIX_DOCTYPE = "Netryx Approval Matrix Rule"
REQUEST_DOCTYPE = "Netryx Approval Request"
TASK_DOCTYPE = "Netryx Approval Task"
LOG_DOCTYPE = "Netryx Approval Log"

ENGINE_DOCTYPES = frozenset(
	{
		DEFINITION_DOCTYPE,
		MATRIX_DOCTYPE,
		REQUEST_DOCTYPE,
		TASK_DOCTYPE,
		LOG_DOCTYPE,
		"Netryx Workflow Stage",
		"Netryx Workflow Condition",
	}
)

# Business DocTypes a Tenant Admin may put under approval, with the ERP module they belong to.
# Only those installed on the tenant site are offered. Returns are the return variants
# (is_return) of Sales Invoice, Delivery Note and Purchase Receipt; stock transfers are
# Stock Entries of type Material Transfer.
WORKFLOW_DOCTYPE_MODULES: dict[str, str] = {
	"Sales Order": "Sales",
	"Quotation": "Sales",
	"Delivery Note": "Sales",
	"Customer": "Sales",
	"Lead": "Sales",
	"Opportunity": "Sales",
	"Sales Invoice": "Finance",
	"Purchase Order": "Purchasing",
	"Purchase Receipt": "Purchasing",
	"Supplier Invoice": "Finance",
	"Purchase Invoice": "Finance",
	"Material Request": "Purchasing",
	"Stock Entry": "Inventory",
	"Stock Transfer": "Inventory",
	"Stock Adjustment": "Inventory",
	"Stock Reconciliation": "Inventory",
	"Expense Claim": "Finance",
	"Leave Application": "General",
	"Employee": "General",
	"Project": "General",
	"Task": "General",
	"ToDo": "General",
	"Event": "General",
	"Note": "General",
	"Netryx Sales Order": "Sales",
	"Netryx Sales Invoice": "Finance",
	"Netryx Delivery Note": "Sales",
	"Netryx Purchase Order": "Purchasing",
	"Netryx Purchase Receipt": "Purchasing",
	"Netryx Supplier Invoice": "Finance",
	"Netryx Stock Transfer": "Inventory",
	"Netryx Stock Adjustment": "Inventory",
	"Netryx Customer": "Sales",
	"Netryx Supplier": "Purchasing",
	"Netryx Item": "Inventory",
	"Netryx Warehouse": "Inventory",
}

MODULES = ("Sales", "Purchasing", "Inventory", "Finance", "General")

SUBMIT_TRIGGERS = ("On Submit", "Before Dispatch", "Before Stock Adjustment", "Before Invoice Submission")
VALUE_CHANGE_TRIGGER = "On Value Change"
TRIGGERS = (*SUBMIT_TRIGGERS[:1], VALUE_CHANGE_TRIGGER, *SUBMIT_TRIGGERS[1:])

# Which DocTypes each submit-style trigger is meant for (used as UI hints only).
TRIGGER_HINTS = {
	"On Submit": "Any submittable document: approval is required before it is submitted.",
	"On Value Change": "Approval is required before the watched field may change.",
	"Before Dispatch": "Delivery Note / Sales Order: approval before goods are dispatched.",
	"Before Stock Adjustment": "Stock Entry / Stock Reconciliation: approval before stock moves.",
	"Before Invoice Submission": "Sales / Purchase Invoice: approval before the invoice is submitted.",
}

ACTION_APPROVE = "Approve"
ACTION_REJECT = "Reject"
ACTION_REQUEST_CHANGES = "Request Changes"
ACTION_DELEGATE = "Delegate"
DECISION_ACTIONS = (ACTION_APPROVE, ACTION_REJECT, ACTION_REQUEST_CHANGES, ACTION_DELEGATE)
COMMENT_REQUIRED_ACTIONS = frozenset({ACTION_REJECT, ACTION_REQUEST_CHANGES, ACTION_DELEGATE})

CONDITION_FIELDS = (
	"Order Amount",
	"Discount Percentage",
	"Department",
	"Warehouse",
	"Credit Status",
	"Transaction Value",
	"Custom Field",
)

# Likely document fields for each business condition, first match on the DocType wins.
CONDITION_FIELD_CANDIDATES: dict[str, tuple[str, ...]] = {
	"Order Amount": ("grand_total", "rounded_total", "total", "net_total", "total_amount"),
	"Transaction Value": ("base_grand_total", "total_amount", "value_difference", "grand_total"),
	"Discount Percentage": ("additional_discount_percentage", "discount_percentage"),
	"Department": ("department",),
	"Warehouse": ("set_warehouse", "from_warehouse", "to_warehouse", "warehouse"),
	"Credit Status": ("credit_limit_exceeded", "credit_status"),
}

OPERATORS = ("=", "!=", ">", ">=", "<", "<=", "in", "not in", "is set", "is not set")
NUMERIC_OPERATORS = frozenset({">", ">=", "<", "<="})

MATRIX_BASES = ("Amount", "Discount Percentage", "Credit Limit Exceeded", "Custom Field")

NUMERIC_FIELDTYPES = frozenset({"Currency", "Float", "Int", "Percent", "Check"})
CONDITION_FIELDTYPES = frozenset(
	{"Currency", "Float", "Int", "Percent", "Check", "Data", "Link", "Select", "Date", "Datetime"}
)

PRIORITIES = ("Low", "Normal", "High", "Urgent")

REQUEST_PENDING = "Pending"
REQUEST_APPROVED = "Approved"
REQUEST_REJECTED = "Rejected"
REQUEST_CHANGES = "Changes Requested"
REQUEST_CANCELLED = "Cancelled"

TASK_OPEN = "Open"

ACTIVE_DOCTYPES_CACHE_KEY = "netryx_wf_active_doctypes"
