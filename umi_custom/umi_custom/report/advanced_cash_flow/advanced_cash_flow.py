# Copyright (c) 2025, BOT Solutions
# Advanced Cash Flow Script Report for ERPNext
#
# Place this file under your app, e.g.:
#   your_app/your_app/report/advanced_cash_flow/advanced_cash_flow.py
#
# Then create the matching JSON and JS in the same folder.
#
# This report computes a cash flow (indirect method by default) with
# working-capital movements and optional account mapping overrides.

from __future__ import annotations
import frappe
from frappe.utils import getdate, flt
from typing import Dict, List, Tuple, Optional
import csv, os

def execute(filters=None):
    filters = frappe._dict(filters or {})
    validate_filters(filters)
    columns = get_columns(filters)
    data, totals = get_data(filters)
    chart = get_chart(data)
    report_summary = get_report_summary(totals)
    return columns, data, None, chart, report_summary

# ----------------------------- Filters ---------------------------------

def validate_filters(f):
    if not f.get("company"):
        f.company = frappe.defaults.get_user_default("Company") or frappe.db.get_single_value("Global Defaults", "default_company")
    if not f.get("from_date") or not f.get("to_date"):
        fiscal = frappe.get_cached_value("Company", f.company, "default_fiscal_year")
        fy = frappe.get_doc("Fiscal Year", fiscal)
        f.from_date = f.get("from_date") or fy.year_start_date
        f.to_date = f.get("to_date") or fy.year_end_date
    if getdate(f.from_date) > getdate(f.to_date):
        frappe.throw("From Date must be before To Date.")
    f.method = f.get("method") or "Indirect"  # Indirect or Direct
    f.include_opening = int(f.get("include_opening") or 0)
    f.mapping_csv_path = f.get("mapping_csv_path")  # optional absolute path on the server filesystem

def get_filters():
    return [
        {"fieldname": "company", "label": "Company", "fieldtype": "Link", "options": "Company", "reqd": 1},
        {"fieldname": "from_date", "label": "From Date", "fieldtype": "Date", "reqd": 1},
        {"fieldname": "to_date", "label": "To Date", "fieldtype": "Date", "reqd": 1},
        {"fieldname": "cost_center", "label": "Cost Center", "fieldtype": "Link", "options": "Cost Center"},
        {"fieldname": "currency", "label": "Currency", "fieldtype": "Link", "options": "Currency"},
        {"fieldname": "method", "label": "Presentation", "fieldtype": "Select", "options": "\nIndirect\nDirect", "default": "Indirect"},
        {"fieldname": "include_opening", "label": "Include Opening Entries", "fieldtype": "Check"},
        {"fieldname": "mapping_csv_path", "label": "Mapping CSV (server path)", "fieldtype": "Data", "description": "Optional absolute path to a CSV with Account -> Section mapping."},
    ]

# ----------------------------- Columns ---------------------------------

def get_columns(filters):
    return [
        {"label": "Section", "fieldname": "section", "fieldtype": "Data", "width": 280},
        {"label": "Note", "fieldname": "note", "fieldtype": "Data", "width": 220},
        {"label": "Amount", "fieldname": "amount", "fieldtype": "Currency", "options": filters.get("currency") or frappe.defaults.get_global_default("currency") or "SAR", "width": 160},
    ]

# ---------------------------- Core Logic --------------------------------

def get_data(filters) -> Tuple[List[Dict], Dict]:
    mapping = load_mapping(filters.get("mapping_csv_path"))
    gle = get_gl_entries(filters)
    pnl = compute_pnl(gle)
    wc_movements, investing, financing, cash_eq_change = classify_movements(gle, mapping)

    rows: List[Dict] = []
    add = rows.append

    add(section_row("Cash flows from operating activities"))
    add(detail_row("Net Income (Loss)", pnl.get("net_profit", 0)))

    for note, amt in pnl.get("non_cash_adjustments", []):
        if abs(amt) > 0.0001:
            add(detail_row(note, amt))

    if wc_movements:
        add(section_row("Changes in working capital"))
        for note, amt in wc_movements:
            if abs(amt) > 0.0001:
                add(detail_row(note, amt))

    cfo = sum(r["amount"] for r in rows if r.get("note") and r["note"] not in ["", None])

    add(blank_row())
    add(section_row("Cash flows from investing activities"))
    for note, amt in investing:
        if abs(amt) > 0.0001:
            add(detail_row(note, amt))
    cfi = sum(amt for _, amt in investing)

    add(blank_row())
    add(section_row("Cash flows from financing activities"))
    for note, amt in financing:
        if abs(amt) > 0.0001:
            add(detail_row(note, amt))
    cff = sum(amt for _, amt in financing)

    add(blank_row())
    add(total_row("Net change in cash & cash equivalents", cfo + cfi + cff))

    if cash_eq_change is not None:
        add(detail_row("Reconciliation to ledger change", cash_eq_change))

    totals = {
        "CFO": cfo, 
        "CFI": cfi, 
        "CFF": cff,
        "Net Change (Computed)": cfo + cfi + cff,
        "Net Change (Ledger Cash)": cash_eq_change
    }

    # ✅ Round all numeric values to 2 decimals
    for r in rows:
        if "amount" in r:
            r["amount"] = round(r["amount"], 2)
    for k in totals:
        totals[k] = round(totals[k] or 0, 2)

    return rows, totals

def load_mapping(path: Optional[str]) -> Dict[str, str]:
    mapping = {}
    if path and os.path.exists(path):
        try:
            with open(path, newline="", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                cand_name, cand_section = None, None
                for col in reader.fieldnames or []:
                    l = col.lower().strip()
                    if "account name" in l or l == "account":
                        cand_name = col
                    if "section" in l or "suggested" in l:
                        cand_section = col
                if not cand_name or not cand_section:
                    return mapping

                count = 0
                for row in reader:
                    nm = (row.get(cand_name) or "").strip()
                    sec = (row.get(cand_section) or "").strip()
                    if nm and sec:
                        mapping[nm] = sec
                        count += 1

                frappe.msgprint(f"✅ Loaded {count} account mappings from {path}")
        except Exception as e:
            frappe.log_error(f"Error loading mapping CSV: {e}", "Cash Flow Report")
    return mapping

def get_gl_entries(f) -> List[Dict]:
    cond = [
        "gl.company = %(company)s",
        "gl.posting_date between %(from_date)s and %(to_date)s",
    ]
    params = {"company": f.company, "from_date": f.from_date, "to_date": f.to_date}

    if f.get("cost_center"):
        cond.append("ifnull(gl.cost_center,'') = %(cost_center)s")
        params["cost_center"] = f.cost_center

    opening_cond = "" if f.include_opening else "and ifnull(gl.is_opening, 'No') = 'No'"

    gle = frappe.db.sql(
        f"""
        select
            gl.name, gl.posting_date, gl.account, gl.party_type, gl.party,
            gl.voucher_type, gl.voucher_no, gl.against,
            gl.debit, gl.credit,
            gl.debit_in_account_currency, gl.credit_in_account_currency,
            acc.account_type, acc.root_type, acc.account_name
        from `tabGL Entry` gl
        left join `tabAccount` acc on acc.name = gl.account
        where {" and ".join(cond)} {opening_cond}
        order by gl.posting_date asc, gl.name asc
        """,
        params,
        as_dict=True,
    )
    return gle

def compute_pnl(gle: List[Dict]) -> Dict:
    income = expense = 0.0
    non_cash_adjustments = []
    for r in gle:
        rt = (r.root_type or "").lower()
        at = (r.account_type or "").lower()
        amount = flt(r.debit) - flt(r.credit)
        if rt == "income":
            income += -amount
        elif rt == "expense":
            expense += amount
            if at in ("depreciation","amortization") or "depreciation" in (r.account or "").lower() or "amortization" in (r.account or "").lower():
                non_cash_adjustments.append(("Add back: " + (r.account_name or r.account), abs(amount)))
    net_profit = income - expense
    return {"income": income, "expense": expense, "net_profit": net_profit, "non_cash_adjustments": rollup_by_note(non_cash_adjustments)}

def classify_movements(gle: List[Dict], mapping: Dict[str,str]):
    by_acc = {}
    for r in gle:
        key = r.account
        by_acc.setdefault(key, {"name": r.account, "account_name": r.account_name, "account_type": (r.account_type or "").lower(),
                                "root_type": (r.root_type or "").lower(), "debit": 0.0, "credit": 0.0})
        by_acc[key]["debit"] += flt(r.debit)
        by_acc[key]["credit"] += flt(r.credit)

    wc, investing, financing = [], [], []
    cash_change, used = 0.0, set()

    for acc, agg in by_acc.items():
        name = agg["account_name"] or acc
        at, rt = agg["account_type"], agg["root_type"]
        delta = flt(agg["debit"]) - flt(agg["credit"])

        sec = mapping.get(name) or mapping.get(acc)
        if sec:
            used.add(name)

        if (sec or "").lower().startswith("cash & equivalent"):
            cash_change += delta
            continue

        # Heuristics for classification
        if not sec:
            if at in ("bank","cash"):
                cash_change += delta
                continue
            if at in ("receivable",) or "debtor" in name.lower():
                wc.append((f"Change in Receivables ({name})", -delta))
                continue
            if at in ("payable",) or "creditor" in name.lower():
                wc.append((f"Change in Payables ({name})", +(-delta)))
                continue
            if at in ("stock","inventory") or "inventory" in name.lower() or "stock" in name.lower():
                wc.append((f"Change in Inventory ({name})", -delta))
                continue
            if at in ("fixed asset","capital work in progress"):
                investing.append((f"Fixed asset movement ({name})", -delta))
                continue
            if at in ("secured loan","unsecured loan","loan","bank overdraft","long term liability"):
                financing.append((f"Loan movement ({name})", +(-delta)))
                continue
            if at in ("equity","share capital","capital stock"):
                financing.append((f"Equity movement ({name})", +(-delta)))
                continue
            if at in ("dividend",):
                financing.append((f"Dividends Paid ({name})", -abs(delta)))
                continue

            if rt == "asset":
                wc.append((f"Change in Other Assets ({name})", -delta))
                continue
            if rt == "liability":
                wc.append((f"Change in Other Liabilities ({name})", +(-delta)))
                continue

        else:
            lsec = sec.lower()
            if "operating" in lsec and "receivable" in lsec:
                wc.append((f"Change in Receivables ({name})", -delta))
            elif "operating" in lsec and "payable" in lsec:
                wc.append((f"Change in Payables ({name})", +(-delta)))
            elif "operating" in lsec and "inventory" in lsec:
                wc.append((f"Change in Inventory ({name})", -delta))
            elif "non-cash" in lsec:
                wc.append((f"Non-Cash Adjustment ({name})", abs(delta)))
            elif "investing" in lsec:
                investing.append((f"Investing movement ({name})", -delta))
            elif "financing" in lsec and "dividend" in lsec:
                financing.append((f"Dividends Paid ({name})", -abs(delta)))
            elif "financing" in lsec:
                financing.append((f"Financing movement ({name})", +(-delta)))
            elif "cash & equivalent" in lsec:
                cash_change += delta
            else:
                if rt == "asset":
                    wc.append((f"Change in Other Assets ({name})", -delta))
                elif rt == "liability":
                    wc.append((f"Change in Other Liabilities ({name})", +(-delta)))

    frappe.msgprint(
        f"ℹ️ Mapping stats: {len(mapping)} total mappings loaded, "
        f"{len(used)} applied, {len(mapping)-len(used)} unused."
    )
    wc, investing, financing = rollup_by_note(wc), rollup_by_note(investing), rollup_by_note(financing)
    return wc, investing, financing, cash_change

def rollup_by_note(pairs: List[Tuple[str, float]]) -> List[Tuple[str, float]]:
    bucket = frappe._dict()
    for note, amt in pairs:
        bucket[note] = bucket.get(note, 0.0) + flt(amt)
    out = sorted(bucket.items(), key=lambda x: abs(x[1]), reverse=True)
    return out

# ---------------------------- UI helpers --------------------------------

def section_row(title: str) -> Dict:
    return {"section": title, "note": "", "amount": 0}

def detail_row(note: str, amount: float) -> Dict:
    return {"section": "", "note": note, "amount": amount}

def total_row(note: str, amount: float) -> Dict:
    return {"section": "Total", "note": note, "amount": amount}

def blank_row() -> Dict:
    return {"section": "", "note": "", "amount": 0}

# ---------------------------- Chart + Summary ---------------------------

def get_chart(data: List[Dict]):
    cfo = cfi = cff = 0.0
    mode = None
    for r in data:
        if r["section"] == "Cash flows from operating activities":
            mode = "CFO"
        elif r["section"] == "Cash flows from investing activities":
            mode = "CFI"
        elif r["section"] == "Cash flows from financing activities":
            mode = "CFF"
        if r["note"] and mode:
            if mode == "CFO": cfo += r["amount"]
            elif mode == "CFI": cfi += r["amount"]
            elif mode == "CFF": cff += r["amount"]

    # ✅ Round chart values to 2 decimals
    cfo, cfi, cff = round(cfo, 2), round(cfi, 2), round(cff, 2)

    return {
        "data": {
            "labels": ["Operating", "Investing", "Financing"],
            "datasets": [{"name": "Cash Flow", "values": [cfo, cfi, cff]}]
        },
        "type": "bar"
    }

def get_report_summary(totals: Dict):
    return [
        {"label": "Operating (CFO)", "value": round(totals.get("CFO", 0), 2), "indicator": "Green" if totals.get("CFO", 0) >= 0 else "Red"},
        {"label": "Investing (CFI)", "value": round(totals.get("CFI", 0), 2), "indicator": "Green" if totals.get("CFI", 0) >= 0 else "Red"},
        {"label": "Financing (CFF)", "value": round(totals.get("CFF", 0), 2), "indicator": "Green" if totals.get("CFF", 0) >= 0 else "Red"},
        {"label": "Net Change (Computed)", "value": round(totals.get("Net Change (Computed)", 0), 2)},
        {"label": "Net Change (Ledger Cash)", "value": round(totals.get("Net Change (Ledger Cash)", 0), 2)},
    ]
