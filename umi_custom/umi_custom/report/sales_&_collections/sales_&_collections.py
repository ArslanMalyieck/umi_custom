import frappe
from frappe import _

def execute(filters=None):
	columns = get_columns()
	data = get_data(filters)
	return columns, data

def get_columns():
	return [
		{"fieldname": "posting_date", "label": _("Date"), "fieldtype": "Date", "width": 150},
		{"fieldname": "project", "label": _("Job Number"), "fieldtype": "Link", "options": "Project", "width": 200},
		{"fieldname": "sales", "label": _("Sales"), "fieldtype": "Currency", "width": 200},
		{"fieldname": "vat_out", "label": _("VAT-OUT"), "fieldtype": "Currency", "width": 200},
		{"fieldname": "invoice_amount", "label": _("Invoice Amount"), "fieldtype": "Currency", "width": 200},
		{"fieldname": "collection", "label": _("Collection"), "fieldtype": "Currency", "width": 200}
	]

def get_data(filters):
	invoice_filters = {
		"docstatus": 1,
		"company": filters.get("company"),
		"is_return": 0
	}

	from_date = filters.get("from_date")
	to_date = filters.get("to_date")

	if from_date and to_date:
		invoice_filters["posting_date"] = ["between", [from_date, to_date]]


	# Step 1: Fetch Sales Invoices
	sales_invoices = frappe.get_all(
		"Sales Invoice",
		fields=["name", "posting_date", "total", "total_taxes_and_charges", "grand_total"],
		filters=invoice_filters
	)

	# Step 2: Get total allocated amounts from Payment Entry Reference
	invoice_names = [inv.name for inv in sales_invoices]
	allocated_map = get_allocated_amounts_for_sales_invoices(invoice_names)

	data = []

	item_filter = {}

	if filters.get("project"):
		item_filter['project'] = filters.get("project")

	for invoice in sales_invoices:
		item_filter['parent'] = invoice.name

		# Step 3: Fetch distinct projects from child items
		project_rows = frappe.get_all(
			"Sales Invoice Item",
			fields=["DISTINCT project"],
			filters=item_filter
		)

		for pr in project_rows:
			project = pr.project or "N/A"
			collection = allocated_map.get(invoice.name, 0)

			data.append({
				"posting_date": invoice.posting_date,
				"project": project,
				"sales": invoice.total,
				"vat_out": invoice.total_taxes_and_charges,
				"invoice_amount": invoice.grand_total,
				"collection": collection
			})

	return data

# ✅ Helper to get allocated amounts like your purchase report
def get_allocated_amounts_for_sales_invoices(invoice_names):
	if not invoice_names:
		return {}

	result = frappe.db.sql("""
		SELECT
			reference_name AS invoice,
			SUM(allocated_amount) AS total_allocated
		FROM `tabPayment Entry Reference`
		WHERE reference_doctype = 'Sales Invoice'
		AND docstatus = 1
		AND reference_name IN %(invoices)s
		GROUP BY reference_name
	""", {"invoices": invoice_names}, as_dict=True)

	return {row.invoice: row.total_allocated for row in result}
