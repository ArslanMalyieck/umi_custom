# File: stock_ledger_with_lcv_breakdown.py
# Report Name: Stock Ledger with LCV Breakdown
# Version-agnostic ERPNext v12 -> v15+, professional LCV distribution

from __future__ import annotations
import json
from collections import defaultdict
from typing import Dict, Any, List, Tuple

import frappe
from frappe.utils import cint, flt, getdate

# ------------------------ Main Execution ------------------------

def execute(filters=None):
	filters = frappe._dict(filters or {})
	validate_filters(filters)

	columns = get_columns_base()

	# Fetch Stock Ledger Entries
	sle = get_stock_ledger_entries(filters)
	if not sle:
		return columns, []

	# Purchase Rate + VAT per item
	purchase_map = build_purchase_info_map(sle)

	# LCV Allocation
	lcv_map, lcv_accounts, total_lcv_map = build_lcv_allocation_map(sle)

	# Dynamic LCV columns per expense account
	account_columns = []
	for acc in sorted(lcv_accounts):
		fieldname = sanitize_fieldname(acc)
		account_columns.append({
			"label": f"LCV: {acc}",
			"fieldname": f"lcv_{fieldname}",
			"fieldtype": "Currency",
			"options": "Company:company:default_currency",
			"width": 140,
		})

	# Extend columns
	columns.extend([
		{"label": "Purchase Rate", "fieldname": "purchase_rate", "fieldtype": "Currency", "options": "Company:company:default_currency", "width": 120},
		{"label": "VAT (Per Item)", "fieldname": "item_vat", "fieldtype": "Currency", "options": "Company:company:default_currency", "width": 130},
	])
	columns.extend(account_columns)
	columns.append({
		"label": "Total LCV Charges (Per Unit)", "fieldname": "total_lcv_charges",
		"fieldtype": "Currency", "options": "Company:company:default_currency", "width": 160
	})
	columns.append({
		"label": "Landed Cost Price", "fieldname": "landed_cost_price",
		"fieldtype": "Currency", "options": "Company:company:default_currency", "width": 160
	})

	# Build final report data
	out: List[Dict[str, Any]] = []
	for d in sle:
		key = (d.voucher_type, d.voucher_no, d.item_code)

		purch = purchase_map.get(key, {})
		lcv = lcv_map.get(key, {})

		row = {
			"posting_date": d.posting_date,
			"posting_time": d.posting_time,
			"item_code": d.item_code,
			"item_name": d.item_name,
			"item_group": d.item_group,
			"brand": d.brand,
			"warehouse": d.warehouse,
			"company": d.company,
			"voucher_type": d.voucher_type,
			"voucher_no": d.voucher_no,
			"voucher_detail_no": d.voucher_detail_no,
			"actual_qty": flt(d.actual_qty),
			"valuation_rate": flt(d.valuation_rate),
			"incoming_rate": flt(d.incoming_rate),
			"stock_value_difference": flt(d.stock_value_difference),
			"batch_no": d.batch_no,
			"serial_no": d.serial_no,
			"stock_uom": d.stock_uom,
			"purchase_rate": flt(purch.get("purchase_rate")),
			"item_vat": flt(purch.get("vat_per_unit")),
		}

		total_lcv = 0.0
		for acc in lcv_accounts:
			amt = flt(lcv.get(acc))
			row[f"lcv_{sanitize_fieldname(acc)}"] = amt
			total_lcv += amt
		row["total_lcv_charges"] = total_lcv

		# Landed Cost Price = Purchase Rate + VAT per unit + LCV per unit
		row["landed_cost_price"] = flt(row["purchase_rate"]) + flt(row["item_vat"]) + total_lcv

		out.append(row)

	# Optional grouping by voucher
	if cint(filters.get("group_by_voucher")):
		out = group_by_voucher_sum_dynamic(out, [c["fieldname"] for c in account_columns] + ["total_lcv_charges", "landed_cost_price"])

	return columns, out

# ------------------------ Validation & Columns ------------------------

def validate_filters(f):
	for key in ("company", "from_date", "to_date"):
		if not f.get(key):
			frappe.throw(f"Missing mandatory filter: {key}")
	if getdate(f.from_date) > getdate(f.to_date):
		frappe.throw("From Date cannot be after To Date.")

def get_columns_base():
	return [
		{"label": "Posting Date", "fieldname": "posting_date", "fieldtype": "Date", "width": 100},
		{"label": "Posting Time", "fieldname": "posting_time", "fieldtype": "Time", "width": 90},
		{"label": "Company", "fieldname": "company", "fieldtype": "Link", "options": "Company", "width": 110},
		{"label": "Item Code", "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 140},
		{"label": "Item Name", "fieldname": "item_name", "fieldtype": "Data", "width": 160},
		{"label": "Item Group", "fieldname": "item_group", "fieldtype": "Link", "options": "Item Group", "width": 120},
		{"label": "Brand", "fieldname": "brand", "fieldtype": "Link", "options": "Brand", "width": 100},
		{"label": "Warehouse", "fieldname": "warehouse", "fieldtype": "Link", "options": "Warehouse", "width": 160},
		{"label": "Voucher Type", "fieldname": "voucher_type", "fieldtype": "Data", "width": 130},
		{"label": "Voucher No", "fieldname": "voucher_no", "fieldtype": "Dynamic Link", "options": "voucher_type", "width": 140},
		{"label": "Voucher Detail", "fieldname": "voucher_detail_no", "fieldtype": "Data", "width": 140},
		{"label": "Actual Qty", "fieldname": "actual_qty", "fieldtype": "Float", "width": 100},
		{"label": "Valuation Rate", "fieldname": "valuation_rate", "fieldtype": "Currency", "options": "Company:company:default_currency", "width": 120},
		{"label": "Incoming Rate", "fieldname": "incoming_rate", "fieldtype": "Currency", "options": "Company:company:default_currency", "width": 120},
		{"label": "Stock Value Diff", "fieldname": "stock_value_difference", "fieldtype": "Currency", "options": "Company:company:default_currency", "width": 130},
		{"label": "Batch", "fieldname": "batch_no", "fieldtype": "Link", "options": "Batch", "width": 110},
		{"label": "Serial No", "fieldname": "serial_no", "fieldtype": "Data", "width": 140},
		{"label": "Stock UOM", "fieldname": "stock_uom", "fieldtype": "Link", "options": "UOM", "width": 90},
	]

# ------------------------ Stock Ledger Entries ------------------------

def get_stock_ledger_entries(filters) -> List[frappe._dict]:
	conds = ["sle.posting_date between %(from_date)s and %(to_date)s", "sle.company = %(company)s"]
	if filters.get("item_code"):
		conds.append("sle.item_code = %(item_code)s")
	if filters.get("warehouse"):
		conds.append("sle.warehouse = %(warehouse)s")
	if filters.get("voucher_type"):
		conds.append("sle.voucher_type = %(voucher_type)s")
	if not cint(filters.get("include_cancelled")):
		conds.append("ifnull(sle.is_cancelled, 0) = 0")
	where = " and ".join(conds)

	sql = f"""
		select
			sle.posting_date, sle.posting_time, sle.company,
			sle.item_code, itm.item_name, itm.item_group, itm.brand, itm.stock_uom,
			sle.warehouse,
			sle.voucher_type, sle.voucher_no, sle.voucher_detail_no,
			sle.actual_qty, sle.valuation_rate, sle.incoming_rate, sle.stock_value_difference,
			sle.batch_no, sle.serial_no
		from `tabStock Ledger Entry` sle
		left join `tabItem` itm on itm.name = sle.item_code
		where {where}
		order by sle.posting_date, sle.posting_time, sle.creation, sle.name
	"""
	return [frappe._dict(x) for x in frappe.db.sql(sql, filters, as_dict=True)]

# ------------------------ Purchase Rate + VAT ------------------------

def build_purchase_info_map(sle_rows: List[frappe._dict]):
	keys = {(d.voucher_type, d.voucher_no) for d in sle_rows
			if d.voucher_type in ("Purchase Receipt", "Purchase Invoice")}
	if not keys: return {}

	purchase_map = {}
	for vt, vn in keys:
		if vt == "Purchase Receipt":
			_merge_purchase_info(purchase_map, vt, vn, "Purchase Receipt Item", "Purchase Taxes and Charges")
		else:
			_merge_purchase_info(purchase_map, vt, vn, "Purchase Invoice Item", "Purchase Taxes and Charges")
	return purchase_map

def _merge_purchase_info(out_map, voucher_type, voucher_no, item_doctype, tax_doctype):
	item_rows = _safe_fetch_item_rows(item_doctype, voucher_no)
	tax_rows = frappe.db.sql(f"""select coalesce(item_wise_tax_detail,'') as item_wise_tax_detail
								from `tab{tax_doctype}` where parent=%s""", (voucher_no,), as_dict=True)
	vat_per_item = defaultdict(float)
	for tr in tax_rows:
		detail = tr.get("item_wise_tax_detail") or ""
		if not detail: continue
		try: parsed = json.loads(detail)
		except Exception: continue
		for item_code, pair in parsed.items():
			amt = flt(pair[1]) if isinstance(pair, (list, tuple)) else flt(pair.get("tax_amount"))
			vat_per_item[item_code] += amt
	for r in item_rows:
		qty = flt(r.get("qty")) or 1
		key = (voucher_type, voucher_no, r.get("item_code"))
		out_map[key] = {
			"purchase_rate": flt(r.get("purchase_rate")),
			"vat_per_unit": (flt(vat_per_item.get(r.get("item_code"))) / qty) if qty else 0
		}

def _safe_fetch_item_rows(item_doctype, voucher_no):
	variants = [
		"item_code, qty, base_net_rate as purchase_rate, base_net_amount as line_amount",
		"item_code, qty, base_rate as purchase_rate, base_amount as line_amount",
		"item_code, qty, rate as purchase_rate, amount as line_amount"
	]
	for sel in variants:
		try:
			rows = frappe.db.sql(f"select {sel} from `tab{item_doctype}` where parent=%s", (voucher_no,), as_dict=True)
			return [{"item_code": r.item_code, "purchase_rate": flt(r.purchase_rate), "line_amount": flt(r.line_amount), "qty": flt(r.qty)} for r in rows]
		except Exception: continue
	return []

# ------------------------ LCV Allocation per item ------------------------

def build_lcv_allocation_map(sle_rows: List[frappe._dict]):
	voucher_keys = {(d.voucher_type, d.voucher_no) for d in sle_rows if d.voucher_type in ("Purchase Receipt", "Purchase Invoice")}
	if not voucher_keys: return {}, set(), {}

	lcv_map = defaultdict(lambda: defaultdict(float))
	total_lcv_map = defaultdict(float)
	account_heads = set()

	lcv_rows = frappe.db.sql("select name from `tabLanded Cost Voucher` where docstatus=1", as_dict=True)
	if not lcv_rows: return {}, set(), {}

	lcv_names = [r.name for r in lcv_rows]
	rel_lcvs = []

	possible_receipt_tables = [
		"Landed Cost Purchase Receipt"
		# "Landed Cost Voucher Purchase Receipt"  # legacy names
	]

	for lcv in lcv_names:
		# frappe.msgprint(frappe.as_json(lcv))
		for tbl in possible_receipt_tables:
			# frappe.msgprint(frappe.as_json(tbl))
			# try:
			rows = frappe.db.sql(
				f"""
				select receipt_document_type as ref_type, receipt_document as ref_no
				from `tab{tbl}`
				where parent=%s
				""",
				(lcv,), as_dict=True
			)
			# frappe.msgprint(frappe.as_json(rows))
			if rows:
				for r in rows:
					# frappe.msgprint(frappe.as_json(r))

					
					rel_lcvs.append(frappe._dict({
						"name": lcv,
						"ref_type": r.ref_type,
						"ref_no": r.ref_no
					}))
				# break
				# frappe.msgprint(frappe.as_json(rel_lcvs))
			# except frappe.db.InternalError:
			# 	continue

	frappe.msgprint(frappe.as_json(rel_lcvs))
	by_vtype = defaultdict(set)
	for vt, vn in voucher_keys: by_vtype[vt].add(vn)
	rel_lcvs = [x for x in rel_lcvs if x.ref_type in by_vtype and x.ref_no in by_vtype[x.ref_type]]
	if not rel_lcvs: return {}, set(), {}

	lcv_items = _safe_fetch_lcv_items([x.name for x in rel_lcvs])
	lcv_taxes = _safe_fetch_lcv_taxes([x.name for x in rel_lcvs])

	items_by_lcv = defaultdict(list)
	for it in lcv_items: items_by_lcv[it.get("lcv")].append(it)

	taxes_by_lcv = defaultdict(list)
	for tx in lcv_taxes:
		taxes_by_lcv[tx.get("lcv")].append(tx)
		if tx.get("account_head"): account_heads.add(tx.get("account_head"))

	voucher_to_lcvs = defaultdict(list)
	for r in rel_lcvs: voucher_to_lcvs[(r.ref_type, r.ref_no)].append(r.name)

	for vt, vn, item_code in {(d.voucher_type, d.voucher_no, d.item_code) for d in sle_rows}:
		for lcv_name in voucher_to_lcvs.get((vt, vn), []):
			item_rows = items_by_lcv.get(lcv_name, [])
			tax_rows = taxes_by_lcv.get(lcv_name, [])

			# Direct allocation (divide per qty)
			for it in item_rows:
				if it.get("item_code") == item_code and it.get("account_head"):
					acc = it.get("account_head")
					qty = flt(it.get("qty")) or 1
					amt = flt(it.get("item_amount")) / qty
					lcv_map[(vt, vn, item_code)][acc] += amt
					total_lcv_map[(vt, vn, item_code)] += amt
					account_heads.add(acc)

			# Proportional allocation for taxes
			total_item_amt = sum(it.get("item_amount") or 0 for it in item_rows) or 0
			if total_item_amt <= 0 or not tax_rows: continue
			match_amt = sum(it.get("item_amount") or 0 for it in item_rows if it.get("item_code") == item_code)
			if match_amt <= 0: continue
			share = match_amt / total_item_amt
			qty = sum(flt(it.get("qty")) for it in item_rows if it.get("item_code") == item_code) or 1
			for tx in tax_rows:
				if not tx.get("account_head"): continue
				amt = (flt(tx.get("tax_amount")) * share) / qty
				lcv_map[(vt, vn, item_code)][tx.get("account_head")] += amt
				total_lcv_map[(vt, vn, item_code)] += amt
				account_heads.add(tx.get("account_head"))

	return lcv_map, account_heads, total_lcv_map

def _safe_fetch_lcv_items(lcv_names: List[str]) -> List[Dict[str, Any]]:
	parents = tuple(lcv_names)
	variants = ["coalesce(base_amount, amount, 0) as item_amount, account_head, item_code, qty",
				"coalesce(amount, 0) as item_amount, account_head, item_code, qty"]
	for sel in variants:
		try:
			rows = frappe.db.sql(f"select parent as lcv, {sel} from `tabLanded Cost Item` where parent in %(parents)s", {"parents": parents}, as_dict=True)
			return rows
		except Exception: continue
	return []

def _safe_fetch_lcv_taxes(lcv_names: List[str]) -> List[Dict[str, Any]]:
	parents = tuple(lcv_names)
	variants = ["coalesce(base_amount, amount, 0) as tax_amount, account_head",
				"coalesce(amount, 0) as tax_amount, account_head"]
	for sel in variants:
		try:
			rows = frappe.db.sql(f"select parent as lcv, {sel} from `tabLanded Cost Taxes and Charges` where parent in %(parents)s", {"parents": parents}, as_dict=True)
			return rows
		except Exception: continue
	return []

# ------------------------ Utilities ------------------------

def sanitize_fieldname(s: str) -> str:
	return "".join(c.lower() if c.isalnum() else "_" for c in (s or "")).strip("_")[:50] or "account"

def group_by_voucher_sum_dynamic(data, fieldnames):
	grouped = []
	current_voucher = None
	total = None
	for row in data:
		key = (row.get("voucher_type"), row.get("voucher_no"))
		if key != current_voucher:
			if total:
				grouped.append(total)
			current_voucher = key
			total = row.copy()
			for f in fieldnames:
				total[f] = 0.0
		for f in fieldnames:
			total[f] += flt(row.get(f))
			grouped.append(row)
		if total:
			total["item_name"] = "Total"
			grouped.append(total)
		return grouped
