import frappe
from frappe.utils import today

def execute(filters=None):
   
    from_date = filters.get("from_date") or "2025-01-01"
    to_date = filters.get("to_date") or today()
    accounts = [
        "Al Safwa marine 907 - GVD",
        "Al Safwa marine 907 - ASMCL",
        "Al Safwa marine 907 - TC"
    ]

    data = []

    sort_index = 1

    for account in accounts:
        # Opening balance
        opening_balance = frappe.db.sql("""
            SELECT IFNULL(SUM(debit - credit), 0)
            FROM `tabGL Entry`
            WHERE account = %s
              AND is_cancelled = 0
              AND posting_date < %s
        """, (account, from_date))[0][0]

        data.append([
            None, account, 0, 0, opening_balance, "Opening", "Opening", sort_index
        ])
        sort_index += 1

        # Transactions
        entries = frappe.db.sql("""
            SELECT
                posting_date, debit, credit, voucher_type, voucher_no
            FROM `tabGL Entry`
            WHERE account = %s
              AND is_cancelled = 0
              AND posting_date BETWEEN %s AND %s
            ORDER BY posting_date, name
        """, (account, from_date, to_date), as_dict=True)

        running_balance = opening_balance

        for e in entries:
            running_balance += e.debit - e.credit
            data.append([
                e.posting_date,
                account,
                e.debit,
                e.credit,
                running_balance,
                e.voucher_type,
                e.voucher_no,
                sort_index
            ])
            sort_index += 1

        # Closing balance
        data.append([
            None, account, 0, 0, running_balance, "Closing", "Closing", sort_index
        ])
        sort_index += 1

    columns = [
        {"label": "Posting Date", "fieldname": "posting_date", "fieldtype": "Date", "width": 120},
        {"label": "Account", "fieldname": "account", "fieldtype": "Data", "width": 250},
        {"label": "Total Debit", "fieldname": "total_debit", "fieldtype": "Currency", "width": 130},
        {"label": "Total Credit", "fieldname": "total_credit", "fieldtype": "Currency", "width": 130},
        {"label": "Balance", "fieldname": "balance", "fieldtype": "Currency", "width": 150},
        {"label": "Voucher Type", "fieldname": "voucher_type", "fieldtype": "Data", "width": 130},
        {"label": "Voucher No", "fieldname": "voucher_no", "fieldtype": "Data", "width": 200},
        {"label": "Sort Order", "fieldname": "sort_order", "fieldtype": "Int", "hidden": 1},
    ]

    # Sort data just in case
    data.sort(key=lambda x: x[-1])

    return columns, data
