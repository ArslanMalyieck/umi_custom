import frappe
from frappe import _
from frappe.utils import cint, flt
from erpnext.accounts.report.financial_statements import (
	get_columns,
	get_data,
	get_filtered_list_for_consolidated_report,
	get_period_list,
)

def execute(filters=None):
	period_list = get_period_list(
		filters.from_fiscal_year,
		filters.to_fiscal_year,
		filters.period_start_date,
		filters.period_end_date,
		filters.filter_based_on,
		filters.periodicity,
		company=filters.company,
	)

	filters.period_start_date = period_list[0]["year_start_date"]

	currency = filters.presentation_currency or frappe.get_cached_value(
		"Company", filters.company, "default_currency"
	)

	asset = get_data(
		filters.company,
		"Asset",
		"Debit",
		period_list,
		only_current_fiscal_year=False,
		filters=filters,
		accumulated_values=filters.accumulated_values,
	)

	liability = get_data(
		filters.company,
		"Liability",
		"Credit",
		period_list,
		only_current_fiscal_year=False,
		filters=filters,
		accumulated_values=filters.accumulated_values,
	)

	equity = get_data(
		filters.company,
		"Equity",
		"Credit",
		period_list,
		only_current_fiscal_year=False,
		filters=filters,
		accumulated_values=filters.accumulated_values,
	)

	provisional_profit_loss, total_credit = get_provisional_profit_loss(
		asset, liability, equity, period_list, filters.company, currency
	)

	message, opening_balance = check_opening_balance(asset, liability, equity)

	# Group current and non-current assets and liabilities
	current_assets, non_current_assets = separate_current_non_current(asset)
	current_liabilities, non_current_liabilities = separate_current_non_current(liability)

	data = []

	# --- ASSETS SECTION ---
	data.append({"account_name": _("ASSETS"), "indent": 0})

	# Non-Current Assets
	data.append({"account_name": _("Non-Current Assets"), "indent": 0})
	data.extend([{**row, "indent": 1} for row in non_current_assets])
	data.append(get_total_row(non_current_assets, _("Total Non-Current Assets"), period_list, currency))

	# Current Assets
	data.append({"account_name": _("Current Assets"), "indent": 0})
	data.extend([{**row, "indent": 1} for row in current_assets])
	data.append(get_total_row(current_assets, _("Total Current Assets"), period_list, currency))

	# TOTAL ASSETS
	data.append(get_total_row(asset, _("TOTAL ASSETS"), period_list, currency))

	# --- LIABILITIES AND EQUITY ---
	data.append({"account_name": _("LIABILITIES AND PARTNERS' EQUITY"), "indent": 0})

	# Non-Current Liabilities
	data.append({"account_name": _("Non-Current Liabilities"), "indent": 0})
	data.extend([{**row, "indent": 1} for row in non_current_liabilities])
	data.append(get_total_row(non_current_liabilities, _("Total Non-Current Liabilities"), period_list, currency))

	# Current Liabilities
	data.append({"account_name": _("Current Liabilities"), "indent": 0})
	data.extend([{**row, "indent": 1} for row in current_liabilities])
	data.append(get_total_row(current_liabilities, _("Total Current Liabilities"), period_list, currency))

	# Total Liabilities
	data.append(get_total_row(liability, _("Total Liabilities"), period_list, currency))

	# Equity
	data.append({"account_name": _("Partners' Equity"), "indent": 0})
	data.extend([{**row, "indent": 1} for row in equity])
	data.append(get_total_row(equity, _("Total Partners' Equity"), period_list, currency))

	# Final Total: Liabilities + Equity
	data.append(get_total_row(liability + equity, _("TOTAL LIABILITIES AND PARTNERS' EQUITY"), period_list, currency))

	if opening_balance and round(opening_balance, 2) != 0:
		unclosed = {
			"account_name": "'" + _("Unclosed Fiscal Years Profit / Loss (Credit)") + "'",
			"account": "'" + _("Unclosed Fiscal Years Profit / Loss (Credit)") + "'",
			"warn_if_negative": True,
			"currency": currency,
		}
		for period in period_list:
			unclosed[period.key] = opening_balance
			if provisional_profit_loss:
				provisional_profit_loss[period.key] = provisional_profit_loss[period.key] - opening_balance

		unclosed["total"] = opening_balance
		data.append(unclosed)

	if provisional_profit_loss:
		data.append(provisional_profit_loss)
	if total_credit:
		data.append(total_credit)

	columns = get_columns(
		filters.periodicity, period_list, filters.accumulated_values, company=filters.company
	)

	chart = get_chart_data(filters, columns, asset, liability, equity, currency)

	report_summary, primitive_summary = get_report_summary(
		period_list, asset, liability, equity, provisional_profit_loss, currency, filters
	)

	return columns, data, message, chart, report_summary, primitive_summary


def separate_current_non_current(accounts):
	current, non_current = [], []
	for row in accounts:
		if not isinstance(row, dict):
			continue
		name = row.get("account_name") or row.get("account") or ""
		if "Current" in name:
			# If account name contains "Current", it's likely a Current Asset or Liability
			current.append(row)
		else:
			non_current.append(row)
	return non_current, current  # <--- Reversed return order to match section labels


def get_total_row(section, label, period_list, currency):
	if not section:
		return {"account_name": label, "currency": currency, "indent": 0}

	total_row = {
		"account_name": label,
		"account": label,
		"warn_if_negative": True,
		"currency": currency,
		"indent": 0,
	}

	for period in period_list:
		period_key = period.key
		total_row[period_key] = sum(flt(row.get(period_key)) for row in section if isinstance(row, dict))

	total_row["total"] = sum(flt(row.get("total")) for row in section if isinstance(row, dict))
	return total_row


def get_provisional_profit_loss(asset, liability, equity, period_list, company, currency=None, consolidated=False):
	provisional_profit_loss = {}
	total_row = {}
	if asset:
		total = total_row_total = 0
		currency = currency or frappe.get_cached_value("Company", company, "default_currency")
		total_row = {
			"account_name": "'" + _("Total (Credit)") + "'",
			"account": "'" + _("Total (Credit)") + "'",
			"warn_if_negative": True,
			"currency": currency,
		}
		has_value = False

		for period in period_list:
			key = period if consolidated else period.key
			total_assets = flt(asset[-2].get(key))
			effective_liability = 0.00

			if liability and liability[-1] == {}:
				effective_liability += flt(liability[-2].get(key))
			if equity and equity[-1] == {}:
				effective_liability += flt(equity[-2].get(key))

			provisional_profit_loss[key] = total_assets - effective_liability
			total_row[key] = provisional_profit_loss[key] + effective_liability

			if provisional_profit_loss[key]:
				has_value = True

			total += flt(provisional_profit_loss[key])
			provisional_profit_loss["total"] = total

			total_row_total += flt(total_row[key])
			total_row["total"] = total_row_total

		if has_value:
			provisional_profit_loss.update({
				"account_name": "'" + _("Provisional Profit / Loss (Credit)") + "'",
				"account": "'" + _("Provisional Profit / Loss (Credit)") + "'",
				"warn_if_negative": True,
				"currency": currency,
			})

	return provisional_profit_loss, total_row


def check_opening_balance(asset, liability, equity):
	opening_balance = 0
	float_precision = cint(frappe.db.get_default("float_precision")) or 2
	if asset:
		opening_balance = flt(asset[-1].get("opening_balance", 0), float_precision)
	if liability:
		opening_balance -= flt(liability[-1].get("opening_balance", 0), float_precision)
	if equity:
		opening_balance -= flt(equity[-1].get("opening_balance", 0), float_precision)

	opening_balance = flt(opening_balance, float_precision)
	if opening_balance:
		return _("Previous Financial Year is not closed"), opening_balance
	return None, None


def get_report_summary(period_list, asset, liability, equity, provisional_profit_loss, currency, filters, consolidated=False):
	net_asset, net_liability, net_equity, net_provisional_profit_loss = 0.0, 0.0, 0.0, 0.0

	if filters.get("accumulated_values"):
		period_list = [period_list[-1]]

	if filters.get("accumulated_in_group_company"):
		period_list = get_filtered_list_for_consolidated_report(filters, period_list)

	for period in period_list:
		key = period if consolidated else period.key
		if asset:
			net_asset += asset[-2].get(key)
		if liability and liability[-1] == {}:
			net_liability += liability[-2].get(key)
		if equity and equity[-1] == {}:
			net_equity += equity[-2].get(key)
		if provisional_profit_loss:
			net_provisional_profit_loss += provisional_profit_loss.get(key)

	return [
		{"value": net_asset, "label": _("Total Asset"), "datatype": "Currency", "currency": currency},
		{"value": net_liability, "label": _("Total Liability"), "datatype": "Currency", "currency": currency},
		{"value": net_equity, "label": _("Total Equity"), "datatype": "Currency", "currency": currency},
		{
			"value": net_provisional_profit_loss,
			"label": _("Provisional Profit / Loss (Credit)"),
			"indicator": "Green" if net_provisional_profit_loss > 0 else "Red",
			"datatype": "Currency",
			"currency": currency,
		},
	], (net_asset - net_liability + net_equity)


def get_chart_data(filters, columns, asset, liability, equity, currency):
	labels = [d.get("label") for d in columns[2:]]

	asset_data, liability_data, equity_data = [], [], []

	for p in columns[2:]:
		if asset:
			asset_data.append(asset[-2].get(p.get("fieldname")))
		if liability:
			liability_data.append(liability[-2].get(p.get("fieldname")))
		if equity:
			equity_data.append(equity[-2].get(p.get("fieldname")))

	datasets = []
	if asset_data:
		datasets.append({"name": _("Assets"), "values": asset_data})
	if liability_data:
		datasets.append({"name": _("Liabilities"), "values": liability_data})
	if equity_data:
		datasets.append({"name": _("Equity"), "values": equity_data})

	chart = {"data": {"labels": labels, "datasets": datasets}}

	chart["type"] = "bar" if not filters.accumulated_values else "line"
	chart["fieldtype"] = "Currency"
	chart["options"] = "currency"
	chart["currency"] = currency

	return chart
