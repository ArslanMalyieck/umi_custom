import frappe
from frappe import _

def execute(filters=None):
    columns = get_columns()
    data = get_data(filters)

    return columns, data


def get_columns():
    return [
        {"label": _("VAT Rate"), "fieldname": "vat_rate", "fieldtype": "Data", "width": 150},
        {"label": _("Transaction Type"), "fieldname": "transaction_type", "fieldtype": "Data", "width": 150},
        {"label": _("VAT Amount"), "fieldname": "vat_amount", "fieldtype": "Currency", "width": 150},
    ]


def get_data(filters):
    vat_accounts = filters.get("account")
    from_date = filters.get("from_date")
    to_date = filters.get("to_date")

    if not vat_accounts or not from_date or not to_date:
        frappe.throw(_("Please select VAT Accounts, From Date, and To Date."))

    data = []

    # Grouped VAT details for different transaction types
    transaction_types = [
        ("Sales Invoice", "Sales"),
        ("Purchase Invoice", "Purchases"),
        ("Expense Claim", "Expense Claims"),
        ("Sales Return", "Sales Returns"),
        ("Purchase Return", "Purchase Returns"),
    ]

    for doctype, transaction_type in transaction_types:
        data.extend(get_vat_details_grouped(vat_accounts, doctype, from_date, to_date, transaction_type))

    # Calculate Net Payable VAT
    net_sales = sum(d["vat_amount"] for d in data if d["transaction_type"] in ["Sales", "Sales Returns"])
    net_purchases = sum(d["vat_amount"] for d in data if d["transaction_type"] in ["Purchases", "Purchase Returns"])
    net_payable = net_sales - net_purchases

    # Append Net Payable summary
    data.append({
        "vat_rate": "Summary",
        "transaction_type": "Net VAT Payable",
        "vat_amount": net_payable,
    })

    # Add blank lines for clarity
    for i in range(len(data) - 1, 0, -1):
        if data[i]["transaction_type"] != data[i - 1]["transaction_type"]:
            data.insert(i, {"vat_rate": "", "transaction_type": "", "vat_amount": None})

    return data


def get_vat_details_grouped(vat_accounts, doctype, from_date, to_date, transaction_type):
    vat_entries = frappe.db.sql(
        """
        SELECT 
            account, 
            sum(debit - credit) as vat_amount
        FROM 
            `tabGL Entry`
        WHERE 
            account IN %(vat_accounts)s
            AND posting_date BETWEEN %(from_date)s AND %(to_date)s
            AND voucher_type = %(doctype)s
        GROUP BY 
            account
        """,
        {
            "vat_accounts": vat_accounts,
            "from_date": from_date,
            "to_date": to_date,
            "doctype": doctype
        },
        as_dict=True
    )

    # Group VAT entries by VAT rate
    grouped_data = {}
    for entry in vat_entries:
        vat_rate = get_vat_rate_from_account(entry["account"])
        if vat_rate not in grouped_data:
            grouped_data[vat_rate] = 0
        grouped_data[vat_rate] += entry["vat_amount"]

    # Ensure zero values for missing VAT rates
    vat_rates = set(get_vat_rate_from_account(account) for account in vat_accounts)
    for vat_rate in vat_rates:
        if vat_rate not in grouped_data:
            grouped_data[vat_rate] = 0

    return [
        {"vat_rate": vat_rate, "transaction_type": transaction_type, "vat_amount": vat_amount}
        for vat_rate, vat_amount in grouped_data.items()
    ]


def get_vat_rate_from_account(account):
    # Extract VAT rate from the account name (e.g., "VAT 15%" -> "15%")
    if "VAT" in account:
        return account.split("VAT")[-1].strip()
    return "Unknown"
