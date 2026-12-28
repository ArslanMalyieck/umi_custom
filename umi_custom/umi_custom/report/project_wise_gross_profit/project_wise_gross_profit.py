import frappe
from frappe.utils import flt

def execute(filters=None):
	filters = frappe._dict(filters or {})

	columns = [
		{"label": "Project", "fieldname": "project", "fieldtype": "Link", "options": "Project", "width": 180},
		{"label": "Sales Amount", "fieldname": "sales", "fieldtype": "Currency", "width": 180},
		{"label": "Purchase Amount", "fieldname": "purchase", "fieldtype": "Currency", "width": 180},
		{"label": "Expense Claim", "fieldname": "expense_claim", "fieldtype": "Currency", "width": 180},
		{"label": "Journal Debit", "fieldname": "journal_debit", "fieldtype": "Currency", "width": 180},
		{"label": "Gross Profit", "fieldname": "gross_profit", "fieldtype": "Currency", "width": 180},
		{"label": "Profit %", "fieldname": "profit_percent", "fieldtype": "Percent", "width": 180},
	]

	projects = frappe.get_all("Project", filters={"company": filters.company}, fields=["name"])
	data = []

	for proj in projects:
		project = proj.name

		# --- Sales ---
		sales = frappe.db.sql("""
			SELECT SUM(si.net_total)
			FROM `tabSales Invoice` si
			JOIN `tabSales Invoice Item` sii ON sii.parent = si.name
			WHERE si.docstatus = 1
			AND si.is_return = 0
			AND si.project = %(project)s
			
			AND si.company = %(company)s
			AND si.posting_date BETWEEN %(from_date)s AND %(to_date)s
		""", {**filters, "project": project}, as_list=1)[0][0] or 0

		sales_return = frappe.db.sql("""
			SELECT SUM(si.net_total)
			FROM `tabSales Invoice` si
			JOIN `tabSales Invoice Item` sii ON sii.parent = si.name
			WHERE si.docstatus = 1
			AND si.is_return = 1
			AND si.project = %(project)s
			
			AND si.company = %(company)s
			AND si.posting_date BETWEEN %(from_date)s AND %(to_date)s
		""", {**filters, "project": project}, as_list=1)[0][0] or 0

		net_sales = flt(sales) + flt(sales_return)

		# --- Purchase ---
		purchase = frappe.db.sql("""
			SELECT SUM(pi.net_total)
			FROM `tabPurchase Invoice` pi
			JOIN `tabPurchase Invoice Item` pii ON pii.parent = pi.name
			WHERE pi.docstatus = 1
			AND pi.is_return = 0
			
			AND pii.project = %(project)s
			AND pi.company = %(company)s
			AND pi.posting_date BETWEEN %(from_date)s AND %(to_date)s
		""", {**filters, "project": project}, as_list=1)[0][0] or 0

		purchase_return = frappe.db.sql("""
			SELECT SUM(pi.net_total)
			FROM `tabPurchase Invoice` pi
			JOIN `tabPurchase Invoice Item` pii ON pii.parent = pi.name
			WHERE pi.docstatus = 1
			AND pi.is_return = 1
			
			AND pii.project = %(project)s
			AND pi.company = %(company)s
			AND pi.posting_date BETWEEN %(from_date)s AND %(to_date)s
		""", {**filters, "project": project}, as_list=1)[0][0] or 0

		net_purchase = flt(purchase) + flt(purchase_return)

		# --- Expense Claims ---
		expense = 0
		if frappe.db.table_exists("Expense Claim Detail") and frappe.db.table_exists("Expense Claim"):
			expense = frappe.db.sql("""
				SELECT SUM(ecd.amount)
				FROM `tabExpense Claim Detail` ecd
				JOIN `tabExpense Claim` ec ON ec.name = ecd.parent
				WHERE ec.docstatus = 1
				AND ec.project = %(project)s
				AND ec.company = %(company)s
				AND ec.posting_date BETWEEN %(from_date)s AND %(to_date)s
			""", {
				"company": filters["company"],
				"from_date": filters["from_date"],
				"to_date": filters["to_date"],
				"project": project
			}, as_list=1)[0][0] or 0

		# --- Journal Entry (Debit) ---
		journal_debit = frappe.db.sql("""
			SELECT SUM(debit - credit)
			FROM `tabGL Entry`
			WHERE project = %(project)s
			AND company = %(company)s
			AND voucher_type = 'Journal Entry'
			AND docstatus = 1
			AND posting_date BETWEEN %(from_date)s AND %(to_date)s
		""", {
			"company": filters["company"],
			"from_date": filters["from_date"],
			"to_date": filters["to_date"],
			"project": project
		}, as_list=1)[0][0] or 0

		gross_profit = net_sales - net_purchase - expense - journal_debit
		profit_percent = (gross_profit / net_sales * 100) if net_sales else 0

		data.append({
			"project": project,
			"sales": net_sales,
			"purchase": net_purchase,
			"expense_claim": expense,
			"journal_debit": journal_debit,
			"gross_profit": gross_profit,
			"profit_percent": profit_percent
		})

	return columns, data
