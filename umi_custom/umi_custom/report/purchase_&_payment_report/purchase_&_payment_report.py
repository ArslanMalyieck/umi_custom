import frappe
from frappe import _, msgprint
from frappe.query_builder.custom import ConstantColumn
from frappe.utils import flt, getdate
from pypika import Order

from erpnext.accounts.party import get_party_account
from erpnext.accounts.report.utils import (
	apply_common_conditions,
	get_journal_entries,
	get_opening_row,
	get_party_details,
	get_payment_entries,
	get_query_columns,
	get_values_for_columns,
)

def execute(filters=None):
	return _execute(filters)

def _execute(filters=None, additional_table_columns=None):
	if not filters:
		filters = {}

	include_payments = filters.get("include_payments")
	invoice_list = get_invoices(filters, get_query_columns(additional_table_columns))
	if include_payments:
		invoice_list += get_payments(filters)

	columns = get_columns(additional_table_columns)

	if not invoice_list:
		msgprint(_("No record found"))
		return columns, []

	invoice_po_pr_map = get_invoice_po_pr_map(invoice_list)
	suppliers = list(set(d.supplier for d in invoice_list))
	supplier_details = get_party_details("Supplier", suppliers)
	company_currency = frappe.get_cached_value("Company", filters.company, "default_currency")

	# ✅ Get total allocated payment amounts
	total_allocated_map = get_allocated_amounts_for_invoices([inv.name for inv in invoice_list])

	res = []
	if include_payments and filters.get("supplier"):
		opening_row = get_opening_row(
			"Supplier", filters.supplier, getdate(filters.from_date), filters.company
		)[0]
		res.append({
			"debit": flt(opening_row.debit),
			"credit": flt(opening_row.credit),
			"balance": flt(opening_row.balance),
		})

	for inv in invoice_list:
		purchase_order = list(set(invoice_po_pr_map.get(inv.name, {}).get("purchase_order", [])))
		purchase_receipt = list(set(invoice_po_pr_map.get(inv.name, {}).get("purchase_receipt", [])))
		project = list(set(invoice_po_pr_map.get(inv.name, {}).get("project", [])))

		row = {
			"voucher_no": inv.name,
			"project": ", ".join(project),
			"posting_date": inv.posting_date,
			"supplier_id": inv.supplier,
			"supplier_name": inv.supplier_name,
			"net_total": inv.base_net_total,
			"total_tax": get_total_tax_amount(inv.name),
			"grand_total": inv.base_grand_total,
			"rounded_total": inv.base_rounded_total,
			"outstanding_amount": inv.outstanding_amount,
			"total_allocated_amount": total_allocated_map.get(inv.name, 0.0)  # ✅ ADDED
		}

		res.append(row)

	if include_payments and filters.get("supplier"):
		running_balance = flt(opening_row.balance)
		for row in res[1:]:
			running_balance += row["debit"] - row["credit"]
			row["balance"] = running_balance

	return columns, res

def get_columns(additional_table_columns=None):
	columns = [
		{"label": _("Vendor Name"), "fieldname": "supplier_name", "fieldtype": "Data", "width": 150},
		{"label": _("Job Order Id"), "fieldname": "project", "fieldtype": "Link", "options": "Project", "width": 150},
		{"label": _("Vendor Invoice Number"), "fieldname": "voucher_no", "fieldtype": "Dynamic Link", "options": "Purchase Invoice", "width": 200},
		{"label": _("Posting Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 200},
		{"label": _("Princiapl Amount"), "fieldname": "net_total", "fieldtype": "Currency", "options": "currency", "width": 150},
		{"label": _("VAT"), "fieldname": "total_tax", "fieldtype": "Currency", "options": "currency", "width": 150},
		{"label": _("Invoice Amount"), "fieldname": "grand_total", "fieldtype": "Currency", "options": "currency", "width": 150},
		{"label": _("Payments"), "fieldname": "total_allocated_amount", "fieldtype": "Currency", "options": "currency", "width": 150},  # ✅ ADDED
	]
	return columns

def get_total_tax_amount(invoice_name):
	tax_rows = frappe.db.sql("""
		SELECT
			CASE add_deduct_tax
				WHEN 'Add' THEN base_tax_amount_after_discount_amount
				ELSE -base_tax_amount_after_discount_amount
			END AS tax_amount
		FROM `tabPurchase Taxes and Charges`
		WHERE parent = %s
		AND category IN ('Total', 'Valuation and Total')
	""", (invoice_name,), as_dict=1)

	return sum(flt(row.tax_amount) for row in tax_rows)

def get_invoices(filters, additional_query_columns):
	pi = frappe.qb.DocType("Purchase Invoice")
	query = (
		frappe.qb.from_(pi)
		.select(
			ConstantColumn("Purchase Invoice").as_("doctype"),
			pi.supplier_name,
			pi.name,
			pi.posting_date,
			pi.credit_to,
			pi.supplier,
			pi.tax_id,
			pi.bill_no,
			pi.bill_date,
			pi.base_net_total,
			pi.base_grand_total,
		)
		.where(pi.docstatus == 1)
		.orderby(pi.posting_date, pi.name, order=Order.desc)
	)

	if additional_query_columns:
		for col in additional_query_columns:
			query = query.select(col)

	if filters.get("supplier"):
		query = query.where(pi.supplier == filters.supplier)
	if filters.get("supplier_group"):
		query = query.where(pi.supplier_group == filters.supplier_group)

	query = apply_common_conditions(filters, query, doctype="Purchase Invoice", child_doctype="Purchase Invoice Item")

	if filters.get("include_payments") and filters.get("supplier"):
		party_account = get_party_account("Supplier", filters.get("supplier"), filters.get("company"), include_advance=True)
		query = query.where(pi.credit_to.isin(party_account))

	return query.run(as_dict=True)

def get_payments(filters):
	args = frappe._dict(
		account="credit_to",
		account_fieldname="paid_to",
		party="supplier",
		party_name="supplier_name",
		party_account=get_party_account("Supplier", filters.supplier, filters.company, include_advance=True)
	)
	payment_entries = get_payment_entries(filters, args)
	journal_entries = get_journal_entries(filters, args)
	return payment_entries + journal_entries

def get_invoice_po_pr_map(invoice_list):
	pi_items = frappe.db.sql(
		"""
		select parent, purchase_order, purchase_receipt, po_detail, project
		from `tabPurchase Invoice Item`
		where parent in (%s) and parenttype='Purchase Invoice'
	"""
		% ", ".join(["%s"] * len(invoice_list)),
		tuple(inv.name for inv in invoice_list),
		as_dict=1,
	)

	invoice_po_pr_map = {}
	for d in pi_items:
		if d.purchase_order:
			invoice_po_pr_map.setdefault(d.parent, frappe._dict()).setdefault("purchase_order", []).append(d.purchase_order)

		pr_list = None
		if d.purchase_receipt:
			pr_list = [d.purchase_receipt]
		elif d.po_detail:
			pr_list = frappe.db.sql_list(
				"""select distinct parent from `tabPurchase Receipt Item`
				where docstatus=1 and purchase_order_item=%s""",
				d.po_detail,
			)

		if pr_list:
			invoice_po_pr_map.setdefault(d.parent, frappe._dict()).setdefault("purchase_receipt", pr_list)

		if d.project:
			invoice_po_pr_map.setdefault(d.parent, frappe._dict()).setdefault("project", []).append(d.project)

	return invoice_po_pr_map

# ✅ New helper to sum allocated amount from Payment Entry References
def get_allocated_amounts_for_invoices(invoice_names):
	if not invoice_names:
		return {}

	result = frappe.db.sql("""
		SELECT
			reference_name AS invoice,
			SUM(allocated_amount) AS total_allocated
		FROM `tabPayment Entry Reference`
		WHERE reference_doctype = 'Purchase Invoice'
		AND docstatus = 1
		AND reference_name IN %(invoices)s
		GROUP BY reference_name
	""", {"invoices": invoice_names}, as_dict=1)

	return {row.invoice: row.total_allocated for row in result}
