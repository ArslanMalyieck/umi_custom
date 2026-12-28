# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
	columns = get_columns()
	
	data = get_data(filters)
	
	return columns, data

def get_columns():
	return [
		{
			"fieldname": "account",
			"label": _("Account"),
			"fieldtype": "Data",
			"width": 400,
		},
		{
			"fieldname": "amount",
			"label": _("Amount"),
			"fieldtype": "Currency",
			"options": "currency",
			"width": 300,
		},
		{
			"fieldname": "indent",
			"label": "",
			"fieldtype": "Int",
			"hidden": 1,
		},
		{
			"fieldname": "is_group",
			"label": "",
			"fieldtype": "Check",
			"hidden": 1,
		}
	]


# def get_columns():
# 	columns = [
# 		{
# 			"fieldname": "account",
# 			"label": _("Account"),
# 			"fieldtype": "Link",
# 			"options": "Account",
# 			"width": 400,
# 		},
# 		{
# 			"fieldname": "amount",
# 			"label": _("Amount"),
# 			"fieldtype": "Currency",
# 			"options": "currency",
# 			"width": 300,
# 		},		
# 	]
	
# 	return columns

def get_data(filters=None):
	data = []

	if not filters.get("company") or not filters.get("from_date") or not filters.get("to_date"):
		frappe.throw("Please set Company, From Date and To Date filters.")

	selected_accounts = []
	if filters.get("account"):
		try:
			selected_accounts = [acc.get("value") if isinstance(acc, dict) else acc for acc in filters.get("account")]
		except Exception:
			pass

	bank_accounts = frappe.get_all(
		"Account",
		filters={
			"account_type": "Bank",
			"is_group": 0,
			"company": filters.get("company")
		},
		fields=["name"]
	)

	# Fetch cash accounts
	cash_accounts = frappe.get_all(
		"Account",
		filters={
			"account_type": "Cash",
			"is_group": 0,
			"company": filters.get("company")
		},
		fields=["name"]
	)

	if selected_accounts:
		bank_accounts = [acc for acc in bank_accounts if acc.name in selected_accounts]
		cash_accounts = [acc for acc in cash_accounts if acc.name in selected_accounts]

	bank_total = process_accounts(bank_accounts, "Sub-Total Cash in Bank", filters, data)
	cash_total = process_accounts(cash_accounts, "Sub-Total Cash on Hand", filters, data)

	data.append({
		"account": "Cash and cash equivalents",
		"amount": bank_total + cash_total
	})

	return data

def process_accounts(account_list, label, filters, data):
	total_all_accounts = 0

	gl_filters = {
		"company": filters.get("company"),
		"posting_date": ["between", [filters.get("from_date"), filters.get("to_date")]],
	}

	if not filters.get("show_cancelled_entries"):
		gl_filters["is_cancelled"] = 0
	
	if filters.get("cost_center"):
		try:
			selected_cost_centers = [cc.get("value") if isinstance(cc, dict) else cc for cc in filters.get("cost_center")]
			gl_filters["cost_center"] = ["in", selected_cost_centers]
		except Exception:
			pass

	for acc in account_list:
		gl_filters["account"] = acc.name

		account_total = 0

		# Group Header Row
		data.append({
			"account": acc.name,
			"amount": "",
			"indent": 0,
			"is_group": 1
		})

		# Step 1: Calculate Opening Balance
		opening_filters = {
			"account": acc.name,
			"company": filters.get("company"),
			"posting_date": ["<", filters.get("from_date")]
		}
		
		if not filters.get("show_cancelled_entries"):
			opening_filters["is_cancelled"] = 0

		if filters.get("cost_center"):
			opening_filters["cost_center"] = gl_filters.get("cost_center")

		opening_entries = frappe.get_all(
			"GL Entry",
			filters=opening_filters,
			fields=["debit", "credit"]
		)
		opening_balance = sum(flt(e.debit) - flt(e.credit) for e in opening_entries)

		data.append({
			"account": "Opening Balance",
			"amount": opening_balance,
			"indent": 1,
			"is_group": 0
		})
		account_total += opening_balance

		# Step 2: Current Period Entries
		gl_entries = frappe.get_all(
			"GL Entry",
			filters=gl_filters,
			fields=["account", "debit", "credit"],
			order_by="posting_date asc, creation asc"
		)

		for entry in gl_entries:
			amount = flt(entry.debit) - flt(entry.credit)
			data.append({
				"account": entry.account,
				"amount": amount,
				"indent": 1,
				"is_group": 0
			})
			account_total += amount

		# Account Subtotal
		data.append({
			"account": "Account Sub-Total",
			"amount": account_total,
			"indent": 0,
			"is_group": 1
		})

		total_all_accounts += account_total

	# Final Subtotal Group
	if account_list:
		data.append({
			"account": label,
			"amount": total_all_accounts
		})

	return total_all_accounts



# def process_accounts(account_list, label, filters, data):
# 	total_all_accounts = 0

# 	gl_filters = {
# 		"company": filters.get("company"),
# 		"posting_date": ["between", [filters.get("from_date"), filters.get("to_date")]],
# 	}

# 	if not filters.get("show_cancelled_entries"):
# 		gl_filters["is_cancelled"] = 0
	
# 	if filters.get("cost_center"):
# 		try:
# 			selected_cost_centers = [cc.get("value") if isinstance(cc, dict) else cc for cc in filters.get("cost_center")]
# 			gl_filters["cost_center"] = ["in", selected_cost_centers]
# 		except Exception:
# 			pass

# 	for acc in account_list:
# 		gl_filters["account"] = acc.name

# 		account_total = 0

# 		# Group Header Row (collapsible)
# 		data.append({
# 			"account": acc.name,
# 			"amount": "",
# 			"indent": 0,
# 			"is_group": 1
# 		})

# 		gl_entries = frappe.get_all(
# 			"GL Entry",
# 			filters=gl_filters,
# 			fields=["account", "debit", "credit"],
# 			order_by="posting_date asc, creation asc"
# 		)

# 		if gl_entries:
# 			for entry in gl_entries:
# 				amount = flt(entry.debit) - flt(entry.credit)
# 				data.append({
# 					"account": entry.account,
# 					"amount": amount,
# 					"indent": 1,
# 					"is_group": 0
# 				})
# 				account_total += amount

# 			data.append({
# 				"account": "Account Sub-Total",
# 				"amount": account_total,
# 				"indent": 0,
# 				"is_group": 1
# 			})

# 			total_all_accounts += account_total

# 	if account_list:
# 		data.append({
# 			"account": label,
# 			"amount": total_all_accounts
# 		})

# 	return total_all_accounts


# def process_accounts(account_list, label, filters, data):
# 	total_all_accounts = 0

# 	gl_filters = {
# 		"company": filters.get("company"),
# 		"posting_date": ["between", [filters.get("from_date"), filters.get("to_date")]],
# 	}

# 	if not filters.get("show_cancelled_entries"):
# 		gl_filters["is_cancelled"] = 0
	
# 	if filters.get("cost_center"):
# 		try:
# 			selected_cost_centers = [cc.get("value") if isinstance(cc, dict) else cc for cc in filters.get("cost_center")]
# 			gl_filters["cost_center"] = ["in", selected_cost_centers]
# 		except Exception:
# 			pass

# 	for acc in account_list:
# 		gl_filters["account"] = acc.name

# 		account_total = 0
# 		gl_entries = frappe.get_all(
# 			"GL Entry",
# 			filters=gl_filters,
# 			fields=["account", "debit", "credit"],
# 			order_by="posting_date asc, creation asc"
# 		)

# 		if gl_entries:
# 			for entry in gl_entries:
# 				amount = flt(entry.debit) - flt(entry.credit)
# 				data.append({
# 					"account": entry.account,
# 					"amount": amount
# 				})
# 				account_total += amount

# 			data.append({
# 				"account": "Account Sub-Total",
# 				"amount": account_total
# 			})

# 			total_all_accounts += account_total

# 	if account_list:
# 		data.append({
# 			"account": label,
# 			"amount": total_all_accounts
# 		})

# 	return total_all_accounts
