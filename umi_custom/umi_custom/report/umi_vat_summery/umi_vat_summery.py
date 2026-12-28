# Copyright (c) 2025, BOT Solutions
# UMI VAT Summary Report for ERPNext

import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
    if not filters:
        filters = {}

    validate_filters(filters)

    company = filters.get("company")
    from_date = filters.get("from_date")
    to_date = filters.get("to_date")
    vat_accounts = filters.get("account") or []
    include_jv = filters.get("include_journal_vouchers")

    columns = get_columns()
    data = []

    # ---------------- Sales Block ----------------
    data.append({"tax": _("--- Sales ---")})

    sales = fetch_sales(vat_accounts, from_date, to_date, company, is_return=0)
    sales_returns = fetch_sales(vat_accounts, from_date, to_date, company, is_return=1)

    for acc, values in sales.items():
        returns = sales_returns.get(acc, {"amount": 0, "vat": 0})
        data.append({
            "tax": acc,
            "sales": values["amount"],
            "credit_notes": -1 * returns["amount"],
            "vat_due": values["vat"] + returns["vat"],
        })

    total_sales = sum(d.get("sales", 0) for d in data if d.get("sales"))
    total_cn = sum(d.get("credit_notes", 0) for d in data if d.get("credit_notes"))
    total_vat_due = sum(d.get("vat_due", 0) for d in data if d.get("vat_due"))

    data.append({
        "tax": _("Total Sales"),
        "sales": total_sales,
        "credit_notes": total_cn,
        "vat_due": total_vat_due,
    })

    # ---------------- Purchases Block ----------------
    data.append({"tax": _("--- Purchases ---")})

    purchases = fetch_purchases(vat_accounts, from_date, to_date, company, is_return=0)
    purchase_returns = fetch_purchases(vat_accounts, from_date, to_date, company, is_return=1)

    for acc, values in purchases.items():
        returns = purchase_returns.get(acc, {"amount": 0, "vat": 0})
        data.append({
            "tax": acc,
            "purchases": values["amount"],
            "debit_notes": -1 * returns["amount"],
            "vat_paid": values["vat"] + returns["vat"],
        })

    total_purchases = sum(d.get("purchases", 0) for d in data if d.get("purchases"))
    total_dn = sum(d.get("debit_notes", 0) for d in data if d.get("debit_notes"))
    total_vat_paid = sum(d.get("vat_paid", 0) for d in data if d.get("vat_paid"))

    data.append({
        "tax": _("Total Purchases"),
        "purchases": total_purchases,
        "debit_notes": total_dn,
        "vat_paid": total_vat_paid,
    })

    # ---------------- VAT from Journal Entries ----------------
    total_vat_journal = 0
    if include_jv:
        journal_vat = fetch_vat_from_gl_entries(vat_accounts, from_date, to_date, company)
        total_vat_journal = sum(journal_vat.values())
        data.append({
            "tax": _("VAT Adjustments (Journal Entries)"),
            "vat_due": total_vat_journal
        })

    # ---------------- Final Summary ----------------
    data.append({"tax": _("--- Summary ---")})

    total_vat_due_current = (total_vat_due - total_vat_paid) - total_vat_journal

    vat_credit_prev = 0
    corrections_prev = 0

    net_vat_due = total_vat_due_current + vat_credit_prev + corrections_prev

    data.append({"tax": _("Total VAT due of current period"), "vat_due": total_vat_due_current})
    data.append({"tax": _("VAT Credit carried from previous period"), "vat_due": vat_credit_prev})
    data.append({"tax": _("Corrections for previous period (-5000 to 5000)"), "vat_due": corrections_prev})
    data.append({"tax": _("Net VAT Due"), "vat_due": net_vat_due})

    return columns, data


# ---------------- Columns ----------------
def get_columns():
    return [
        {"label": _("Tax"), "fieldname": "tax", "fieldtype": "Data", "width": 220},
        {"label": _("Sales"), "fieldname": "sales", "fieldtype": "Currency", "width": 150},
        {"label": _("Credit notes issued this period"), "fieldname": "credit_notes", "fieldtype": "Currency", "width": 180},
        {"label": _("VAT Due"), "fieldname": "vat_due", "fieldtype": "Currency", "width": 150},
        {"label": _("Purchases"), "fieldname": "purchases", "fieldtype": "Currency", "width": 150},
        {"label": _("Debit notes issued this period"), "fieldname": "debit_notes", "fieldtype": "Currency", "width": 180},
        {"label": _("VAT Paid"), "fieldname": "vat_paid", "fieldtype": "Currency", "width": 150},
    ]


# ---------------- Validation ----------------
def validate_filters(filters):
    required = ["company", "from_date", "to_date", "account"]
    missing = [r for r in required if not filters.get(r)]
    if missing:
        frappe.throw(_("Please select: {0}").format(", ".join(missing)))


# ---------------- Fetch Sales ----------------
def fetch_sales(vat_accounts, from_date, to_date, company, is_return):
    rows = frappe.db.sql("""
        SELECT
            st.account_head AS account,
            SUM(s.base_net_total) AS amount,
            SUM(s.base_total_taxes_and_charges) AS vat
        FROM `tabSales Invoice` s
        LEFT JOIN `tabSales Taxes and Charges` st ON st.parent = s.name
        WHERE st.account_head IN %(vat_accounts)s
            AND s.posting_date BETWEEN %(from_date)s AND %(to_date)s
            AND s.docstatus = 1
            AND s.is_return = %(is_return)s
            AND s.company = %(company)s
        GROUP BY st.account_head
    """, {
        "vat_accounts": vat_accounts,
        "from_date": from_date,
        "to_date": to_date,
        "is_return": is_return,
        "company": company
    }, as_dict=True)

    return {r["account"]: {"amount": flt(r["amount"]), "vat": flt(r["vat"])} for r in rows}


# ---------------- Fetch Purchases ----------------
def fetch_purchases(vat_accounts, from_date, to_date, company, is_return):
    rows = frappe.db.sql("""
        SELECT
            pt.account_head AS account,
            SUM(p.base_net_total) AS amount,
            SUM(pt.tax_amount) AS vat
        FROM `tabPurchase Invoice` p
        LEFT JOIN `tabPurchase Taxes and Charges` pt ON pt.parent = p.name
        WHERE pt.account_head IN %(vat_accounts)s
            AND p.posting_date BETWEEN %(from_date)s AND %(to_date)s
            AND p.docstatus = 1
            AND p.is_return = %(is_return)s
            AND p.company = %(company)s
        GROUP BY pt.account_head
    """, {
        "vat_accounts": vat_accounts,
        "from_date": from_date,
        "to_date": to_date,
        "is_return": is_return,
        "company": company
    }, as_dict=True)

    return {r["account"]: {"amount": flt(r["amount"]), "vat": flt(r["vat"])} for r in rows}


# ---------------- Fetch VAT Adjustments from GL ----------------
def fetch_vat_from_gl_entries(vat_accounts, from_date, to_date, company):
    rows = frappe.db.sql("""
        SELECT
            gle.account AS account,
            SUM(
                CASE
                    WHEN gle.debit > 0 THEN gle.debit
                    WHEN gle.credit > 0 THEN -gle.credit
                    ELSE 0
                END
            ) AS vat_adjustment
        FROM `tabGL Entry` gle
        WHERE gle.account IN %(vat_accounts)s
            AND gle.voucher_type = 'Journal Entry'
            AND gle.posting_date BETWEEN %(from_date)s AND %(to_date)s
            AND gle.is_cancelled = 0
            AND gle.docstatus = 1
            AND gle.company = %(company)s
        GROUP BY gle.account
    """, {
        "vat_accounts": vat_accounts,
        "from_date": from_date,
        "to_date": to_date,
        "company": company
    }, as_dict=True)

    return {r["account"]: flt(r["vat_adjustment"]) for r in rows}
