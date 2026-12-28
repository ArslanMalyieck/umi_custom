# Copyright (c) 2013, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import cstr, flt
from datetime import datetime, date, timedelta
from erpnext.accounts.report.financial_statements import (
	get_columns,
	get_cost_centers_with_children,
	get_data,
	get_filtered_list_for_consolidated_report,
	get_period_list,
)
from erpnext.accounts.report.profit_and_loss_statement.profit_and_loss_statement import (
	get_net_profit_loss,
)
from erpnext.accounts.utils import get_fiscal_year


def execute(filters=None):
	if not filters:
		filters = frappe._dict({})

	period_list = get_period_list(
		filters.from_fiscal_year,
		filters.to_fiscal_year,
		filters.period_start_date,
		filters.period_end_date,
		filters.filter_based_on,
		filters.periodicity,
		company=filters.company,
	)

	cash_flow_sections = get_cash_flow_accounts()

	# compute net profit / loss
	income = get_data(
		filters.company,
		"Income",
		"Credit",
		period_list,
		filters=filters,
		accumulated_values=filters.get("accumulated_values"),
		ignore_closing_entries=True,
		ignore_accumulated_values_for_fy=True,
	)
	expense = get_data(
		filters.company,
		"Expense",
		"Debit",
		period_list,
		filters=filters,
		accumulated_values=filters.get("accumulated_values"),
		ignore_closing_entries=True,
		ignore_accumulated_values_for_fy=True,
	)

	net_profit_loss = get_net_profit_loss(income, expense, period_list, filters.company)

	data = []
	summary_data = {}
	company_currency = frappe.get_cached_value("Company", filters.company, "default_currency")

	for cash_flow_section in cash_flow_sections:
		section_data = []
		data.append(
			{
				"section_name": "'" + cash_flow_section["section_header"] + "'",
				"parent_section": None,
				"indent": 0.0,
				"section": cash_flow_section["section_header"],
			}
		)

		# Add net profit/loss under first section
		if len(data) == 1 and net_profit_loss:
			net_profit_loss.update(
				{
					"indent": 1,
					"parent_section": cash_flow_sections[0]["section_header"],
					"section": net_profit_loss["account"],
				}
			)
			data.append(net_profit_loss)
			section_data.append(net_profit_loss)

		# Default ERPNext account type rows
		for row in cash_flow_section["account_types"]:
			# ✅ Special case: show each Fixed Asset account individually
			if cash_flow_section["section_name"] == "Investing" and row["account_type"] == "Fixed Asset":
				accounts = frappe.get_all(
					"Account",
					filters={"account_type": "Fixed Asset", "is_group": 0, "company": filters.company},
					pluck="name",
				)

				for account_name in accounts:
					account_row = get_accounts_gl_data(
						filters.company, [account_name], period_list, filters.get("accumulated_values"), filters
					)

					# Show only if account has any value
					if abs(account_row["total"]) > 0:
						account_row.update(
							{
								"section_name": account_name,
								"section": account_name,
								"indent": 1,
								"accounts": [account_name],
								"parent_section": cash_flow_section["section_header"],
								"currency": company_currency,
								"view": "General Ledger",
								"doctype": "GL Entry",
								"filters": {
									"account": ["=", account_name],
									"from_date": filters.get("period_start_date") or filters.get("from_date"),
									"to_date": filters.get("period_end_date") or filters.get("to_date"),
									"company": filters.company,
								},
							}
						)
						data.append(account_row)
						section_data.append(account_row)

			# ✅ All other account types remain summarized
			else:
				row_data = get_account_type_based_data(
					filters.company, row["account_type"], period_list, filters.get("accumulated_values"), filters
				)
				accounts = frappe.get_all(
					"Account",
					filters={"account_type": row["account_type"], "is_group": 0},
					pluck="name",
				)
				row_data.update(
					{
						"section_name": row["label"],
						"section": row["label"],
						"indent": 1,
						"accounts": accounts,
						"parent_section": cash_flow_section["section_header"],
						"currency": company_currency,
					}
				)
				data.append(row_data)
				section_data.append(row_data)

		# ----------------------------
		# Custom additions (Operations)
		# ----------------------------
		if cash_flow_section["section_name"] == "Operations":
			candidate_accounts = frappe.get_all(
				"Account",
				filters={"is_group": 0},
				fields=["name", "parent_account", "account_type", "root_type"],
			)

			# ---- Prepaid Expenses ----
			prepaid_accounts = [
				a["name"]
				for a in candidate_accounts
				if (a.get("account_type") or "").lower() == "current asset"
				and "prepaid" in (a.get("parent_account") or "").lower()
			]
			if prepaid_accounts:
				data.append(
					make_custom_row(
						"Prepaid Expenses",
						prepaid_accounts,
						company_currency,
						cash_flow_section,
						filters,
						period_list,
					)
				)
				section_data.append(data[-1])

			# ---- Petty Cash ----
			petty_accounts = [
				a["name"]
				for a in candidate_accounts
				if (a.get("account_type") or "").lower() in ("cash", "bank", "current asset")
				and "petty cash" in (a.get("parent_account") or "").lower()
			]
			if petty_accounts:
				data.append(
					make_custom_row(
						"Petty Cash",
						petty_accounts,
						company_currency,
						cash_flow_section,
						filters,
						period_list,
					)
				)
				section_data.append(data[-1])

			# ---- VAT Payable ----
			# Include all accounts with account_type == "Tax" (case-insensitive)
			vat_accounts = [
				a["name"]
				for a in candidate_accounts
				if (a.get("account_type") or "").lower() == "tax"
			]
			if vat_accounts:
				data.append(
					make_custom_row(
						"VAT Payable",
						vat_accounts,
						company_currency,
						cash_flow_section,
						filters,
						period_list,
					)
				)
				section_data.append(data[-1])

			# ---- End of Service Provision ----
			eos_keywords = (
				"end of service",
				"end of services",
				"service provision",
				"service provisions",
				"eos",
			)
			eos_accounts = [
				a["name"]
				for a in candidate_accounts
				if (
					((a.get("account_type") or "").lower() in ("payable", "current liability"))
					or (a.get("root_type") and (a.get("root_type") or "").lower() == "liability")
				)
				and any(k in ((a.get("name") or "") + " " + (a.get("parent_account") or "")).lower() for k in eos_keywords)
			]
			if eos_accounts:
				data.append(
					make_custom_row(
						"End of Service Provision",
						eos_accounts,
						company_currency,
						cash_flow_section,
						filters,
						period_list,
					)
				)
				section_data.append(data[-1])

			# ---- Accrued Expenses ----
			accrued_accounts = [
				a["name"]
				for a in candidate_accounts
				if "accrued expenses" in (a.get("parent_account") or "").lower()
				or "accrued expenses" in (a.get("name") or "").lower()
			]
			if accrued_accounts:
				data.append(
					make_custom_row(
						"Accrued Expenses",
						accrued_accounts,
						company_currency,
						cash_flow_section,
						filters,
						period_list,
					)
				)
				section_data.append(data[-1])

			# ---- Short-Term Deposits ----
			# Match parent_account containing "short-term deposits" (case-insensitive).
			# Also handle variations like "short term deposits" by removing hyphens.
			short_term_accounts = [
				a["name"]
				for a in candidate_accounts
				if "short term deposits" in ((a.get("name") or "").replace("-", " ").lower())
			]
			if short_term_accounts:
				data.append(
					make_custom_row(
						"Short-Term Deposits",
						short_term_accounts,
						company_currency,
						cash_flow_section,
						filters,
						period_list,
					)
				)
				section_data.append(data[-1])
			#--------------advance pyt------------
			# ---- Advance PYT ----
			advance_pyt_accounts = [
				a["name"]
				for a in candidate_accounts
				if (a.get("parent_account") or "").lower() == "2107 - unearned revenues - umi".lower()
				and "advance pyt" in (a.get("name") or "").lower()
			]

			if advance_pyt_accounts:
				data.append(
					make_custom_row(
						"Advance PYT",
						advance_pyt_accounts,
						company_currency,
						cash_flow_section,
						filters,
						period_list,
					)
				)
				section_data.append(data[-1])




		# ----------------------------
		# Custom additions (Financing)
		# ----------------------------
		if cash_flow_section["section_name"] == "Financing":
			candidate_accounts = frappe.get_all(
				"Account",
				filters={"is_group": 0},
				fields=["name", "account_type", "parent_account"],
			)

			# ---- Current Liabilities ----
			current_liability_accounts = [
				a["name"]
				for a in candidate_accounts
				if (a.get("account_type") or "").lower() == "current liability"
			]
			if current_liability_accounts:
				data.append(
					make_custom_row(
						"Current Liabilities",
						current_liability_accounts,
						company_currency,
						cash_flow_section,
						filters,
						period_list,
					)
				)
				section_data.append(data[-1])
			# ---- Increase in Debt ----
			increase_in_debt_accounts = [
				a["name"]
				for a in candidate_accounts
				if a.get("name") == "210401 - Borrowed Capital"
			]

			if increase_in_debt_accounts:
				data.append(
					make_custom_row(
						"Increase in Debt",
						increase_in_debt_accounts,
						company_currency,
						cash_flow_section,
						filters,
						period_list,
					)
				)
				section_data.append(data[-1])


			# ---- Increase in other non current liabilities ----
			# ---- Increase in other non current liabilities ----
			# current_liability_accounts = [
			# 	a["name"]
			# 	for a in candidate_accounts
			# 	if (a.get("account_type") or "").strip().lower() == "current liability"
			# ]

			# # frappe.msgprint(frappe.as_json(current_liability_accounts))

			# if current_liability_accounts:
			# 	data.append(
			# 		make_custom_row(
			# 			"Increase in other non current liabilities",
			# 			current_liability_accounts,
			# 			company_currency,
			# 			cash_flow_section,
			# 			filters,
			# 			period_list,
			# 		)
			# 	)
			# 	section_data.append(data[-1])

		add_total_row_account(
			data,
			section_data,
			cash_flow_section["section_footer"],
			period_list,
			company_currency,
			summary_data,
			filters,
		)
	


	add_total_row_account(
		data, data, _("Net Change in Cash"), period_list, company_currency, summary_data, filters
	)
	opening_row = get_cash_equivalents_balance(filters.company, filters, period_list)
	if opening_row:
		opening_row_data = {
			"section_name": _(opening_row["label"]),
			"section": _(opening_row["label"]),
			"parent_section": None,  # ✅ Independent section, not nested
			"indent": 0.0,           # ✅ Same visual level as Net Change in Cash
			"currency": company_currency,
			"accounts": opening_row["accounts"],
			"view": "General Ledger",
			"doctype": "GL Entry",
			"filters": {"account": ["in", opening_row["accounts"]]},
		}
		for period in period_list:
			opening_row_data[period["key"]] = opening_row["balance"]
		opening_row_data["total"] = opening_row["balance"]

		data.append({})  # Optional: blank line for separation
		data.append(opening_row_data)
		ending_row_data = {
			"section_name": _("Cash and Cash Equivalents at End of Period"),
			"section": _("Cash and Cash Equivalents at End of Period"),
			"parent_section": None,
			"indent": 0.0,
			"currency": company_currency,
		}

		ending_total = 0

		for period in period_list:
			key = period["key"]

			opening_val = opening_row_data.get(key, 0) or 0
			net_change_val = summary_data.get(_("Net Change in Cash"), 0)
			# frappe.msgprint(frappe.as_json(net_change_val))

			ending_val = opening_val + net_change_val

			ending_row_data[key] = ending_val
			ending_total += ending_val

		ending_row_data["total"] = opening_row_data.get("total", 0) + summary_data.get(_("Net Change in Cash"), 0)

		data.append(ending_row_data)


	columns = get_columns(filters.periodicity, period_list, filters.get("accumulated_values"), filters.company, True)

	chart = get_chart_data(columns, data, company_currency)
	report_summary = get_report_summary(summary_data, company_currency)

	return columns, data, None, chart, report_summary


# -----------------------------
# Helper Functions
# -----------------------------
def make_custom_row(label, accounts, company_currency, cash_flow_section, filters, period_list):
	row_data = get_accounts_gl_data(filters.company, accounts, period_list, filters.get("accumulated_values"), filters)
	row_data.update(
		{
			"section_name": _(label),
			"section": _(label),
			"indent": 1,
			"accounts": accounts,
			"parent_section": cash_flow_section["section_header"],
			"currency": company_currency,
			"view": "General Ledger",
			"doctype": "GL Entry",
			"filters": {
				"account": ["in", accounts],
				"from_date": filters.get("period_start_date") or filters.get("from_date"),
				"to_date": filters.get("period_end_date") or filters.get("to_date"),
				"company": filters.company,
			},
		}
	)
	return row_data


# def get_cash_equivalents_balance(company, filters, period_list):
# 	if not period_list or not period_list[0].get("from_date"):
# 		return None

# 	start_date = period_list[0]["from_date"]
# 	if isinstance(start_date, datetime):
# 		start_date = start_date.date()

# 	cash_accounts = frappe.get_all(
# 		"Account",
# 		filters={"company": company, "is_group": 0, "account_type": ["in", ["Cash", "Bank"]]},
# 		fields=["name"],
# 	)

# 	if not cash_accounts:
# 		return None

# 	account_names = [a["name"] for a in cash_accounts]
# 	placeholders = ", ".join(["%s"] * len(account_names))
# 	frappe.msgprint(frappe)
# 	query = f"""
# 		SELECT COALESCE(SUM(debit) - SUM(credit), 0)
# 		FROM `tabGL Entry`
# 		WHERE company = %s
# 			AND posting_date <= %s
# 			AND account IN ({placeholders})
# 			AND (is_opening = 'Yes' OR is_opening IS NULL)
# 			AND (is_cancelled = 'No' OR is_cancelled IS NULL)
# 	"""
# 	params = [company, start_date] + account_names
# 	result = frappe.db.sql(query, params, as_list=True)
# 	opening_balance = result[0][0] if result and result[0][0] else 0.0

# 	return {
# 		"label": _("Cash and Cash Equivalents at Beginning of Period"),
# 		"balance": flt(opening_balance),
# 		"accounts": account_names,
# 	}

# from datetime import datetime, date, timedelta

def get_cash_equivalents_balance(company, filters, period_list, use_previous_closing=True):
	if not period_list or not period_list[0].get("from_date"):
		return None

	start_date = period_list[0]["from_date"]
	if isinstance(start_date, datetime):
		start_date = start_date.date()

	cash_accounts = frappe.get_all(
		"Account",
		filters={"company": company, "is_group": 0, "account_type": ["in", ["Cash", "Bank"]]},
		pluck="name",
	)

	if not cash_accounts:
		return None

	account_names = cash_accounts

	# Determine date for balance
	if use_previous_closing:
		balance_date = start_date - timedelta(days=1)
	else:
		fiscal_year_start, _ = get_fiscal_year(start_date, company)
		balance_date = fiscal_year_start

	placeholders = ", ".join(["%s"] * len(account_names))
	query = f"""
		SELECT COALESCE(SUM(debit) - SUM(credit), 0)
		FROM `tabGL Entry`
		WHERE company = %s
		AND posting_date <= %s
		AND account IN ({placeholders})
		AND (is_cancelled = 'No' OR is_cancelled IS NULL)
	"""
	params = [company, balance_date] + account_names
	result = frappe.db.sql(query, params, as_list=True)
	balance = result[0][0] if result and result[0][0] else 0.0

	return {
		"label": frappe._("Cash and Cash Equivalents at Beginning of Period"),
		"balance": flt(balance),
		"accounts": account_names,
	}

def get_cash_flow_accounts():
	return [
		{
			"section_name": "Operations",
			"section_footer": _("Net Cash from Operations"),
			"section_header": _("Cash Flow from Operations"),
			"account_types": [
				{"account_type": "Depreciation", "label": _("Depreciation")},
				{"account_type": "Receivable", "label": _("Net Change in Accounts Receivable")},
				{"account_type": "Payable", "label": _("Net Change in Accounts Payable")},
				{"account_type": "Stock", "label": _("Net Change in Inventory")},
			],
		},
		{
			"section_name": "Investing",
			"section_footer": _("Net Cash from Investing"),
			"section_header": _("Cash Flow from Investing"),
			"account_types": [{"account_type": "Fixed Asset", "label": _("Net Change in Fixed Asset")}],
		},
		{
			"section_name": "Financing",
			"section_footer": _("Net Cash from Financing"),
			"section_header": _("Cash Flow from Financing"),
			"account_types": [{"account_type": "Equity", "label": _("Net Change in Equity")}],
		},
	]


def get_account_type_based_data(company, account_type, period_list, accumulated_values, filters):
	data = {}
	total = 0
	for period in period_list:
		start_date = get_start_date(period, accumulated_values, company)
		local_filters = frappe._dict(filters.copy())
		local_filters.start_date = start_date
		local_filters.end_date = period["to_date"]
		local_filters.account_type = account_type

		amount = get_account_type_based_gl_data(company, local_filters)
		if amount and account_type == "Depreciation":
			amount *= -1

		total += amount
		data.setdefault(period["key"], amount)

	data["total"] = total
	return data


def get_account_type_based_gl_data(company, filters=None):
	filters = frappe._dict(filters or {})
	cond = ""

	if filters.get("include_default_book_entries"):
		company_fb = frappe.get_cached_value("Company", company, "default_finance_book")
		cond = """ AND (finance_book in ({}, {}, '') OR finance_book IS NULL)
			""".format(
			frappe.db.escape(filters.finance_book),
			frappe.db.escape(company_fb),
		)
	else:
		cond = " AND (finance_book in (%s, '') OR finance_book IS NULL)" % (frappe.db.escape(cstr(filters.finance_book)))

	if filters.get("cost_center"):
		filters.cost_center = get_cost_centers_with_children(filters.cost_center)
		cond += " and cost_center in %(cost_center)s"

	gl_sum = frappe.db.sql_list(
		"""
		select sum(credit) - sum(debit)
		from `tabGL Entry`
		where company=%(company)s and posting_date >= %(start_date)s and posting_date <= %(end_date)s
			and voucher_type != 'Period Closing Voucher'
			AND (is_opening = 'No' OR is_opening IS NULL)
			AND (is_cancelled = 'No' OR is_cancelled IS NULL)
			and account in ( SELECT name FROM tabAccount WHERE account_type = %(account_type)s) {cond}
		""".format(cond=cond),
		filters,
	)

	return gl_sum[0] if gl_sum and gl_sum[0] else 0


def get_accounts_gl_data(company, accounts, period_list, accumulated_values, filters):
	data = {}
	total = 0
	for period in period_list:
		start_date = get_start_date(period, accumulated_values, company)
		local_filters = frappe._dict(filters.copy())
		local_filters.start_date = start_date
		local_filters.end_date = period["to_date"]
		local_filters.accounts = tuple(accounts) if isinstance(accounts, (list, tuple)) else (accounts,)

		amount = frappe.db.sql(
			"""
			SELECT SUM(credit) - SUM(debit)
			FROM `tabGL Entry`
			WHERE company = %(company)s
				AND posting_date BETWEEN %(start_date)s AND %(end_date)s
				AND account IN %(accounts)s
				AND voucher_type != 'Period Closing Voucher'
				AND (is_opening = 'No' OR is_opening IS NULL)
				AND (is_cancelled = 'No' OR is_cancelled IS NULL)
			""",
			local_filters,
			as_list=1,
		)

		amt = amount[0][0] if amount and amount[0][0] else 0
		data[period["key"]] = amt
		total += amt

	data["total"] = total
	return data


def get_start_date(period, accumulated_values, company):
	# If not accumulated and the period has a specific from_date, use it,
	# otherwise use the year_start_date or fiscal year start when accumulated.
	if not accumulated_values and period.get("from_date"):
		return period["from_date"]

	start_date = period["year_start_date"]
	if accumulated_values:
		start_date = get_fiscal_year(period.get("to_date"), company=company)[1]
	return start_date


def add_total_row_account(out, data, label, period_list, currency, summary_data, filters, consolidated=False):
	total_row = {
		"section_name": "'" + _("{0}").format(label) + "'",
		"section": "'" + _("{0}").format(label) + "'",
		"currency": currency,
	}
	summary_data[label] = 0

	if filters.get("accumulated_in_group_company"):
		period_list = get_filtered_list_for_consolidated_report(filters, period_list)

	for row in data:
		if row.get("parent_section"):
			for period in period_list:
				key = period if consolidated else period["key"]
				total_row.setdefault(key, 0.0)
				total_row[key] += row.get(key, 0.0)
				summary_data[label] += row.get(key)

			total_row.setdefault("total", 0.0)
			total_row["total"] += row.get("total", 0.0)

	out.append(total_row)
	out.append({})


def get_report_summary(summary_data, currency):
	return [{"value": v, "label": k, "datatype": "Currency", "currency": currency} for k, v in summary_data.items()]


def get_chart_data(columns, data, currency):
	labels = [d.get("label") for d in columns[2:]]
	datasets = [
		{
			"name": section.get("section").replace("'", ""),
			"values": [section.get(d.get("fieldname")) for d in columns[2:]],
		}
		for section in data
		if section.get("parent_section") is None and section.get("currency")
	]
	if datasets:
		datasets = datasets[:-1] if len(datasets) > 1 else datasets

	chart = {"data": {"labels": labels, "datasets": datasets}, "type": "bar"}
	chart["fieldtype"] = "Currency"
	chart["options"] = "currency"
	chart["currency"] = currency
	return chart
