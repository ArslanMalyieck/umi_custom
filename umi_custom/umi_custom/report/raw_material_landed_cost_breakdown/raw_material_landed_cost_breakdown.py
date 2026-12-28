# Raw Material Landed Cost Breakdown (covers PI-applied and PR-applied LCVs)
# Works with:
# - Doctype:  Landed Cost Voucher   -> `tabLanded Cost Voucher`
# - Child:    Landed Cost Item      -> `tabLanded Cost Item`   (your rename)
# - Amount:   Applicable Charges    -> backticked: `Applicable Charges`

import re
import frappe
from frappe.utils import flt

def execute(filters=None):
	filters = filters or {}
	from_date = filters.get("from_date")
	to_date = filters.get("to_date")
	item_code = filters.get("item_code")
	top_n_heads = int(filters.get("top_n_heads") or 0)   # 0 = show all heads
	show_per_qty = bool(int(filters.get("show_per_qty") or 1))
	show_pr_rows = bool(int(filters.get("show_pr_rows") or 0))
	if show_pr_rows:
		return _run_pr_view(filters)  # PR rows directly
	# else: fall through to your existing PI-based logic

	pr_link_field = _detect_pr_link_field()  # 'pr_detail' or 'purchase_receipt_item' or None

	# 1) Purchase Invoice Items in scope
	pi_items = frappe.db.sql(
		f"""
		SELECT
			pii.name        AS pii_rowname,
			pii.parent      AS pi_no,
			pi.posting_date AS posting_date,
			pi.supplier     AS supplier,
			pii.item_code   AS item_code,
			pii.item_name   AS item_name,
			pii.qty         AS qty,
			pii.base_rate   AS base_rate,
			pii.base_amount AS base_amount,
			{"pii.`" + pr_link_field + "`" if pr_link_field else "NULL"} AS pr_item
		FROM `tabPurchase Invoice Item` AS pii
		JOIN `tabPurchase Invoice`     AS pi  ON pi.name = pii.parent
		WHERE pi.docstatus = 1
		{("AND pi.posting_date >= %(from_date)s" if from_date else "")}
		{("AND pi.posting_date <= %(to_date)s"   if to_date   else "")}
		{("AND pii.item_code   = %(item_code)s"  if item_code else "")}
		ORDER BY pi.posting_date DESC, pii.parent, pii.item_code
		""",
		{"from_date": from_date, "to_date": to_date, "item_code": item_code},
		as_dict=True,
	)
	if not pi_items:
		return _columns([], show_per_qty), []

	# Prepare PI base rows and link sets
	base_rows = {}
	pi_nos = set()
	pr_item_links = set()
	for r in pi_items:
		key = (r.pi_no, r.item_code)
		base_rows[key] = {
			"PI Date": r.posting_date,
			"Supplier": r.supplier,
			"Purchase Invoice": r.pi_no,
			"Item": r.item_code,
			"Item Name": r.item_name,
			"Qty": flt(r.qty),
			"Base Rate (SAR)": flt(r.base_rate or 0),
		}
		pi_nos.add(r.pi_no)
		if r.pr_item:
			pr_item_links.add(r.pr_item)

	# Derive PR documents from the PR item links (if any)
	pr_docs = _pr_docs_from_pr_items(pr_item_links) if pr_item_links else []

	# 2) Fetch LCV lines (both PI- and PR-applied) from your renamed child table
	lcvi = frappe.db.sql(
		"""
		SELECT
			lcvi.parent                AS lcv_no,
			lcvi.receipt_document_type AS rdt,
			lcvi.receipt_document      AS rd,
			lcvi.item_code             AS item_code,               -- may be NULL for PR-applied entries
			COALESCE(lcvi.`applicable_charges`, lcvi.amount, 0) AS allocated_amount
		FROM `tabLanded Cost Item` AS lcvi
		JOIN `tabLanded Cost Voucher` AS lcv ON lcv.name = lcvi.parent
		WHERE lcv.docstatus = 1
		AND (
				(lcvi.receipt_document_type = 'Purchase Invoice' AND lcvi.receipt_document IN %(pi_nos)s)
				{pr_clause}
			)
		""".format(
			pr_clause="OR (lcvi.receipt_document_type = 'Purchase Receipt' AND lcvi.receipt_document IN %(pr_docs)s)" if pr_docs else ""
		),
		{"pi_nos": tuple(pi_nos) or ("",), "pr_docs": tuple(pr_docs) or ("",)},
		as_dict=True,
	)
	if not lcvi:
		# No landed cost rows in scope; return only base columns
		return _columns([], show_per_qty), list(base_rows.values())

	# 3) Total per LCV to compute each LCI line's ratio
	lcv_tot = frappe._dict()
	for row in lcvi:
		lcv_tot[row.lcv_no] = lcv_tot.get(row.lcv_no, 0) + flt(row.allocated_amount)

	# 4) Expense heads per LCV
	heads = frappe.db.sql(
		"""
		SELECT
			lctc.parent          AS lcv_no,
			lctc.expense_account AS expense_account,
			COALESCE(lctc.base_amount, lctc.amount, 0) AS head_amount
		FROM `tabLanded Cost Taxes and Charges` AS lctc
		WHERE lctc.parent IN %(lcv_list)s
		""",
		{"lcv_list": tuple({r.lcv_no for r in lcvi}) or ("",)},
		as_dict=True,
	)
	heads_by_lcv = {}
	for h in heads:
		heads_by_lcv.setdefault(h.lcv_no, []).append(h)

	# 5) PR items (names, item_code, qty) for PR docs in scope
	pr_items_rows = _get_pr_items_for_docs(pr_docs) if pr_docs else []
	pr_items_by_pr = {}
	for r in pr_items_rows:
		pr_items_by_pr.setdefault(r.pr_no, []).append(r)

	# 6) Build PR-item -> PI-keys mapping (pi_no, item_code, pi_qty)
	pr_item_to_pi_keys = {}
	if pr_link_field:
		for pi in pi_items:
			pr_item_row = pi.pr_item
			if pr_item_row:
				pr_item_to_pi_keys.setdefault(pr_item_row, []).append((pi.pi_no, pi.item_code, flt(pi.qty)))

	# 7) Allocate amounts into {(pi_no,item_code): {expense_head: amount}}
	allocations = {}
	for r in lcvi:
		total_alloc = lcv_tot.get(r.lcv_no) or 0
		if not total_alloc:
			continue
		per_heads = heads_by_lcv.get(r.lcv_no, [])
		if not per_heads:
			continue

		# Base multiplier for this LCI row relative to its LCV
		lci_ratio = flt(r.allocated_amount) / total_alloc if total_alloc else 0

		if r.rdt == "Purchase Invoice":
			# Direct PI-applied LCV line -> allocate to (PI, item_code)
			key = (r.rd, r.item_code)
			if key not in base_rows:
				# Some LCI rows may not have item_code; if so, spread by all PI lines of that PI by qty
				if r.item_code:
					continue
				# Spread by all PI lines under that PI (qty-weighted)
				group_keys = [k for k in base_rows if k[0] == r.rd]
				qty_sum = sum(flt(base_rows[k]["Qty"]) for k in group_keys) or 0
				for k in group_keys:
					share = (flt(base_rows[k]["Qty"]) / qty_sum) if qty_sum else 0
					for h in per_heads:
						amt = flt(h.head_amount) * lci_ratio * share
						_add_alloc(allocations, k, h.expense_account, amt)
				continue

			# Normal case: item_code present and key exists
			for h in per_heads:
				amt = flt(h.head_amount) * lci_ratio
				_add_alloc(allocations, key, h.expense_account, amt)

		else:
			# PR-applied LCV line -> fan out by PR Items (qty-weighted), then map to PI Items
			pr_no = r.rd
			pr_list = pr_items_by_pr.get(pr_no) or []
			if not pr_list:
				continue

			# If this LCI line has item_code, restrict to matching PR items; else use all PR items for that PR
			candidate_pr_items = [x for x in pr_list if (not r.item_code or x.item_code == r.item_code)]
			if not candidate_pr_items:
				continue

			total_pr_qty = sum(flt(x.qty) for x in candidate_pr_items) or 0
			if not total_pr_qty:
				continue

			for pr_it in candidate_pr_items:
				pr_share = (flt(pr_it.qty) / total_pr_qty) if total_pr_qty else 0
				# Push pr_share down to PI rows that reference this PR item, qty-weighted
				linked_pi_keys = pr_item_to_pi_keys.get(pr_it.pr_item_row, [])
				if not linked_pi_keys:
					# No PI yet or no link — skip attribution (optional: collect separately if you want)
					continue

				total_pi_qty = sum(k[2] for k in linked_pi_keys) or 0
				for (pi_no, ic, pi_qty) in linked_pi_keys:
					pi_share = (pi_qty / total_pi_qty) if total_pi_qty else 0
					for h in per_heads:
						amt = flt(h.head_amount) * lci_ratio * pr_share * pi_share
						_add_alloc(allocations, (pi_no, ic), h.expense_account, amt)

	# 8) Dynamic head columns (+ optional top N)
	all_heads = set()
	for d in allocations.values():
		for hn in d:
			all_heads.add(hn)

	keep_heads = set(all_heads)
	if top_n_heads and len(all_heads) > top_n_heads:
		totals_by_head = {}
		for d in allocations.values():
			for hn, amt in d.items():
				totals_by_head[hn] = totals_by_head.get(hn, 0) + flt(amt)
		keep_heads = {h for h, _ in sorted(totals_by_head.items(), key=lambda x: x[1], reverse=True)[:top_n_heads]}

	head_labels = sorted(list(keep_heads))
	include_others = (keep_heads != all_heads)

	# 9) Build data rows
	data = []
	for key, base in base_rows.items():
		qty = flt(base["Qty"])
		row = {
			"PI Date": base["PI Date"],
			"Supplier": base["Supplier"],
			"Purchase Invoice": base["Purchase Invoice"],
			"Item": base["Item"],
			"Item Name": base["Item Name"],
			"Qty": qty,
			"Base Rate (SAR)": flt(base["Base Rate (SAR)"]),
		}
		total_heads_amt = 0.0
		alloc = allocations.get(key, {})
		for label in head_labels:
			amt = flt(alloc.get(label, 0))
			row[_fname(label, per_qty=False)] = amt
			if show_per_qty:
				row[_fname(label, per_qty=True)] = (amt / qty) if qty else 0
			total_heads_amt += amt

		if include_others:
			others_amt = 0.0
			for hn, amt in alloc.items():
				if hn not in keep_heads:
					others_amt += flt(amt)
			row["others_total"] = others_amt
			if show_per_qty:
				row["others_per_qty"] = (others_amt / qty) if qty else 0
			total_heads_amt += others_amt

		row["Final Landed Rate (SAR)"] = flt(row["Base Rate (SAR)"]) + ((total_heads_amt / qty) if qty else 0)
		data.append(row)

	columns = _columns(head_labels, show_per_qty, include_others)
	return columns, data


# ----------------- helpers -----------------

def _detect_pr_link_field():
	meta = frappe.get_meta("Purchase Invoice Item")
	if meta.has_field("pr_detail"):
		return "pr_detail"
	if meta.has_field("purchase_receipt_item"):
		return "purchase_receipt_item"
	return None

def _pr_docs_from_pr_items(pr_item_rownames):
	"""Return PR document names for given PR Item rownames."""
	if not pr_item_rownames:
		return []
	rows = frappe.db.sql(
		"""
		SELECT parent FROM `tabPurchase Receipt Item`
		WHERE name IN %(n)s
		""",
		{"n": tuple(pr_item_rownames)},
		as_list=True,
	)
	return [r[0] for r in rows]

def _get_pr_items_for_docs(pr_docs):
	if not pr_docs:
		return []
	return frappe.db.sql(
		"""
		SELECT
			pri.parent AS pr_no,
			pri.name   AS pr_item_row,
			pri.item_code,
			pri.qty
		FROM `tabPurchase Receipt Item` AS pri
		WHERE pri.parent IN %(docs)s
		""",
		{"docs": tuple(pr_docs)},
		as_dict=True,
	)

def _add_alloc(allocations, key, head_name, amount):
	d = allocations.setdefault(key, {})
	d[head_name] = d.get(head_name, 0) + flt(amount)

def _fname(label, per_qty=False):
	base = re.sub(r"[^a-zA-Z0-9]+", "_", label or "").strip("_").lower() or "head"
	return f"{base}__per_qty" if per_qty else f"{base}__total"

def _columns(head_labels, show_per_qty=True, include_others=False):
	cols = [
		{"label": "PI Date", "fieldname": "PI Date", "fieldtype": "Date", "width": 95},
		{"label": "Supplier", "fieldname": "Supplier", "fieldtype": "Link", "options": "Supplier", "width": 140},
		{"label": "Purchase Invoice", "fieldname": "Purchase Invoice", "fieldtype": "Link", "options": "Purchase Invoice", "width": 160},
		{"label": "Item", "fieldname": "Item", "fieldtype": "Link", "options": "Item", "width": 140},
		{"label": "Item Name", "fieldname": "Item Name", "fieldtype": "Data", "width": 180},
		{"label": "Qty", "fieldname": "Qty", "fieldtype": "Float", "width": 80},
		{"label": "Base Rate (SAR)", "fieldname": "Base Rate (SAR)", "fieldtype": "Currency", "width": 130},
	]
	for label in head_labels:
		cols.append({"label": f"{label} Total", "fieldname": _fname(label, False), "fieldtype": "Currency", "width": 130})
		if show_per_qty:
			cols.append({"label": f"{label}/Qty", "fieldname": _fname(label, True), "fieldtype": "Currency", "width": 110})
	if include_others:
		cols.append({"label": "Others Total", "fieldname": "others_total", "fieldtype": "Currency", "width": 130})
		if show_per_qty:
			cols.append({"label": "Others/Qty", "fieldname": "others_per_qty", "fieldtype": "Currency", "width": 110})
	cols.append({"label": "Final Landed Rate (SAR)", "fieldname": "Final Landed Rate (SAR)", "fieldtype": "Currency", "width": 160})
	return cols

def _run_pr_view(filters):
	"""Direct PR-based landed-cost breakdown (no PI mapping)."""
	from_date = filters.get("from_date")
	to_date = filters.get("to_date")
	item_code = filters.get("item_code")
	top_n_heads = int(filters.get("top_n_heads") or 0)
	show_per_qty = bool(int(filters.get("show_per_qty") or 1))

	# 1) Get PR Items in scope
	pr_items = frappe.db.sql(
		"""
		SELECT
			pr.posting_date   AS pr_date,
			pr.supplier       AS supplier,
			pri.parent        AS pr_no,
			pri.name          AS pr_item_row,
			pri.item_code     AS item_code,
			pri.item_name     AS item_name,
			pri.qty           AS qty,
			pri.base_rate     AS base_rate
		FROM `tabPurchase Receipt Item` AS pri
		JOIN `tabPurchase Receipt`     AS pr ON pr.name = pri.parent
		WHERE pr.docstatus=1
		{date_from}
		{date_to}
		{item_f}
		ORDER BY pr.posting_date DESC, pri.parent, pri.item_code
		""".format(
			date_from=("AND pr.posting_date >= %(from_date)s" if from_date else ""),
			date_to=("AND pr.posting_date <= %(to_date)s" if to_date else ""),
			item_f=("AND pri.item_code = %(item_code)s" if item_code else "")
		),
		{"from_date": from_date, "to_date": to_date, "item_code": item_code},
		as_dict=True,
	)
	if not pr_items:
		return _columns_pr([], show_per_qty), []

	# Base rows keyed by (pr_no, pr_item_row)
	base_rows = {}
	pr_docs = set()
	for r in pr_items:
		key = (r.pr_no, r.pr_item_row)
		base_rows[key] = {
			"PR Date": r.pr_date,
			"Supplier": r.supplier,
			"Purchase Receipt": r.pr_no,
			"PR Item": r.pr_item_row,
			"Item": r.item_code,
			"Item Name": r.item_name,
			"Qty": flt(r.qty),
			"Base Rate (SAR)": flt(r.base_rate or 0),
		}
		pr_docs.add(r.pr_no)

	# 2) Fetch LCV lines applied to these PRs (child table + your amount field)
	lcvi = frappe.db.sql(
		"""
		SELECT
			lcvi.parent                AS lcv_no,
			lcvi.receipt_document      AS pr_no,
			lcvi.item_code             AS item_code,   -- may be NULL
			COALESCE(lcvi.`applicable_charges`, lcvi.amount, 0) AS allocated_amount
		FROM `tabLanded Cost Item` AS lcvi
		JOIN `tabLanded Cost Voucher` AS lcv ON lcv.name = lcvi.parent
		WHERE lcv.docstatus=1
		AND lcvi.receipt_document_type='Purchase Receipt'
		AND lcvi.receipt_document IN %(pr_docs)s
		""",
		{"pr_docs": tuple(pr_docs)},
		as_dict=True,
	)
	if not lcvi:
		return _columns_pr([], show_per_qty), list(base_rows.values())

	# 3) Totals per LCV for ratio
	lcv_tot = frappe._dict()
	for row in lcvi:
		lcv_tot[row.lcv_no] = lcv_tot.get(row.lcv_no, 0) + flt(row.allocated_amount)

	# 4) Expense heads per LCV
	heads = frappe.db.sql(
		"""
		SELECT
			lctc.parent          AS lcv_no,
			lctc.expense_account AS expense_account,
			COALESCE(lctc.base_amount, lctc.amount, 0) AS head_amount
		FROM `tabLanded Cost Taxes and Charges` AS lctc
		WHERE lctc.parent IN %(lcv_list)s
		""",
		{"lcv_list": tuple({r.lcv_no for r in lcvi})},
		as_dict=True,
	)
	heads_by_lcv = {}
	for h in heads:
		heads_by_lcv.setdefault(h.lcv_no, []).append(h)

	# 5) Build PR -> list(PR items) map to split by qty (and by item_code if present)
	pr_items_by_pr = {}
	for r in pr_items:
		pr_items_by_pr.setdefault(r.pr_no, []).append(r)

	# 6) Allocate per PR, per head, proportionally to PR item qty
	allocations = {}  # {(pr_no, pr_item_row): {head: amount}}
	for r in lcvi:
		per_heads = heads_by_lcv.get(r.lcv_no, [])
		if not per_heads:
			continue
		tot = lcv_tot.get(r.lcv_no) or 0
		if not tot:
			continue
		lci_ratio = flt(r.allocated_amount) / tot

		pr_list = pr_items_by_pr.get(r.pr_no) or []
		if not pr_list:
			continue

		# If LCI line has item_code, restrict to those PR items; else use all PR items under that PR
		candidates = [x for x in pr_list if (not r.item_code  == r.item_code == r.item_code)]
		if not candidates:
			# safer: fall back to all PR items
			candidates = pr_list

		total_pr_qty = sum(flt(x["qty"]) for x in candidates) or 0
		if not total_pr_qty:
			continue

		for it in candidates:
			pr_share = flt(it["qty"]) / total_pr_qty
			for h in per_heads:
				amt = flt(h.head_amount) * lci_ratio * pr_share
				_add_alloc(allocations, (it["pr_no"], it["pr_item_row"]), h.expense_account, amt)

	# 7) Dynamic columns (+ optional Top N)
	all_heads = set()
	for d in allocations.values():
		for hn in d:
			all_heads.add(hn)

	keep_heads = set(all_heads)
	if top_n_heads and len(all_heads) > top_n_heads:
		totals_by_head = {}
		for d in allocations.values():
			for hn, amt in d.items():
				totals_by_head[hn] = totals_by_head.get(hn, 0) + flt(amt)
		keep_heads = {h for h, _ in sorted(totals_by_head.items(), key=lambda x: x[1], reverse=True)[:top_n_heads]}

	head_labels = sorted(list(keep_heads))
	include_others = (keep_heads != all_heads)

	# 8) Build data rows
	data = []
	for key, base in base_rows.items():
		qty = flt(base["Qty"])
		row = base.copy()
		total_heads_amt = 0.0
		alloc = allocations.get(key, {})
		for label in head_labels:
			amt = flt(alloc.get(label, 0))
			row[_fname(label, per_qty=False)] = amt
			if show_per_qty:
				row[_fname(label, per_qty=True)] = (amt / qty) if qty else 0
			total_heads_amt += amt

		if include_others:
			others_amt = 0.0
			for hn, amt in alloc.items():
				if hn not in keep_heads:
					others_amt += flt(amt)
			row["others_total"] = others_amt
			if show_per_qty:
				row["others_per_qty"] = (others_amt / qty) if qty else 0
			total_heads_amt += others_amt

		row["Final Landed Rate (SAR)"] = flt(row["Base Rate (SAR)"]) + ((total_heads_amt / qty) if qty else 0)
		data.append(row)

	return _columns_pr(head_labels, show_per_qty, include_others), data


def _columns_pr(head_labels, show_per_qty=True, include_others=False):
	cols = [
		{"label": "PR Date", "fieldname": "PR Date", "fieldtype": "Date", "width": 95},
		{"label": "Supplier", "fieldname": "Supplier", "fieldtype": "Link", "options": "Supplier", "width": 140},
		{"label": "Purchase Receipt", "fieldname": "Purchase Receipt", "fieldtype": "Link", "options": "Purchase Receipt", "width": 170},
		{"label": "PR Item", "fieldname": "PR Item", "fieldtype": "Data", "hidden": 1},
		{"label": "Item", "fieldname": "Item", "fieldtype": "Link", "options": "Item", "width": 140},
		{"label": "Item Name", "fieldname": "Item Name", "fieldtype": "Data", "width": 180},
		{"label": "Qty", "fieldname": "Qty", "fieldtype": "Float", "width": 80},
		{"label": "Base Rate (SAR)", "fieldname": "Base Rate (SAR)", "fieldtype": "Currency", "width": 130},
	]
	for label in head_labels:
		cols.append({"label": f"{label} Total", "fieldname": _fname(label, False), "fieldtype": "Currency", "width": 130})
		if show_per_qty:
			cols.append({"label": f"{label}/Qty", "fieldname": _fname(label, True), "fieldtype": "Currency", "width": 110})
	if include_others:
		cols.append({"label": "Others Total", "fieldname": "others_total", "fieldtype": "Currency", "width": 130})
		if show_per_qty:
			cols.append({"label": "Others/Qty", "fieldname": "others_per_qty", "fieldtype": "Currency", "width": 110})
	cols.append({"label": "Final Landed Rate (SAR)", "fieldname": "Final Landed Rate (SAR)", "fieldtype": "Currency", "width": 160})
	return cols