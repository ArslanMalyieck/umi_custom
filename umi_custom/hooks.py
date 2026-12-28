app_name = "umi_custom"
app_title = "UMI Custom"
app_publisher = "Metadaftr"
app_description = "Consolidated UMI customizations app"
app_email = "info@metadaftr.com"
app_license = "mit"

before_install = "umi_custom.install.before_install"
after_install = "umi_custom.install.after_install"
after_migrate = ["umi_custom.install.after_migrate"]

doctype_js = {
	"Sales Invoice": "public/js/sales_invoice.js",
	"Sales Order": "public/js/sales_order.js",
}

override_doctype_class = {
	"Report": "umi_custom.overrides.report.UmiReport",
	"Sales Invoice Additional Fields": "umi_custom.overrides.ksa.UmiSalesInvoiceAdditionalFields",
	"Opening Invoice Creation Tool": "umi_custom.overrides.opening_invoice_creation_tool.UmiOpeningInvoiceCreationTool",
}

report_override = {
	"Stock Ledger": "umi_custom.overrides_reports.stock_ledger.execute",
}

before_request = [
	"umi_custom.overrides.ksa.apply_ksa_cancel_patch",
]

fixtures = [
	{"dt": "Role"},
	{"dt": "Workflow State"},
	{"dt": "Workflow Action Master"},
	{"dt": "Custom Field"},
	{"dt": "Property Setter"},
	{"dt": "Client Script"},
	{"dt": "Server Script"},
	{"dt": "Custom DocPerm"},
	{"dt": "Report"},
	{"dt": "Print Format"},
	{"dt": "Number Card"},
	{"dt": "Workspace"},
	{"dt": "Workflow"},
	{"dt": "Notification"},
	{"dt": "Email Template"},
	{"dt": "Letter Head"},
	{"dt": "Terms and Conditions"},
	{"dt": "Custom HTML Block"},
	{"dt": "Document Naming Rule"},
	{"dt": "Translation"},
]
