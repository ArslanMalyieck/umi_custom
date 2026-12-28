import frappe
from frappe.utils import flt

def execute(filters=None):
    # Get columns and data for the report
    columns = get_columns()
    data = []

    # Fetch and process data for each document type
    sales_invoice_data = fetch_sales_invoice_data(filters)
    purchase_invoice_data = fetch_purchase_invoice_data(filters)
    expense_claim_data = fetch_expense_claim_data(filters)
    journal_entry_data = fetch_journal_entry_data(filters)

    # Organize data by villa
    villa_data = organize_data_by_villa(
        sales_invoice_data, 
        purchase_invoice_data, 
        expense_claim_data, 
        journal_entry_data
    )

    # Compile data rows for the report
    for villa, transactions in villa_data.items():
        # Add villa header row with collapsible section flag
        data.append({
            "villa": villa,
            "transaction_type": "Villa",
            "is_header": 1  # Special flag for JavaScript to interpret as a section header
        })

        # Add each transaction for the villa
        for transaction in transactions:
            data.append(transaction)

        # Add total row for each villa
        total_row = calculate_totals(transactions)
        total_row.update({
            "villa": villa,
            "transaction_type": "Total"
        })
        data.append(total_row)

    return columns, data

def get_columns():
    # Define column headers and field names
    return [
        {"label": "Villa", "fieldname": "villa", "fieldtype": "Data", "width": 120},
        {"label": "Account", "fieldname": "account", "fieldtype": "Data", "width": 120},
        
        # Sales Invoice Columns
        {"label": "Sales Invoice Date", "fieldname": "si_date", "fieldtype": "Date", "width": 100},
        {"label": "Sales Invoice Amount", "fieldname": "si_amount", "fieldtype": "Currency", "width": 120},
        {"label": "Sales Tax Amount", "fieldname": "si_tax_amount", "fieldtype": "Currency", "width": 120},
        {"label": "Sales Net Amount", "fieldname": "si_net_amount", "fieldtype": "Currency", "width": 120},

        # Purchase Invoice Columns
        {"label": "Purchase Invoice Date", "fieldname": "pi_date", "fieldtype": "Date", "width": 100},
        {"label": "Purchase Invoice Amount", "fieldname": "pi_amount", "fieldtype": "Currency", "width": 120},
        {"label": "Purchase Tax Amount", "fieldname": "pi_tax_amount", "fieldtype": "Currency", "width": 120},
        {"label": "Purchase Net Amount", "fieldname": "pi_net_amount", "fieldtype": "Currency", "width": 120},

        # Expense Claim Columns
        {"label": "Expense Claim Date", "fieldname": "ec_date", "fieldtype": "Date", "width": 100},
        {"label": "Expense Claim Amount", "fieldname": "ec_amount", "fieldtype": "Currency", "width": 120},

        # Journal Entry Columns
        {"label": "Journal Entry Date", "fieldname": "je_date", "fieldtype": "Date", "width": 100},
        {"label": "Journal Entry Amount", "fieldname": "je_amount", "fieldtype": "Currency", "width": 120},
    ]

def fetch_sales_invoice_data(filters):
    if not frappe.db.has_column("Sales Invoice", "villa"):
        return []
    sales_invoices = frappe.db.sql("""
        SELECT 
            si.villa,
            si.posting_date AS si_date,
            sii.expense_account AS account,
            sii.amount AS si_amount,
            stc.rate AS si_tax_rate
        FROM `tabSales Invoice Item` sii
        JOIN `tabSales Invoice` si ON sii.parent = si.name
        LEFT JOIN `tabSales Taxes and Charges` stc ON stc.parent = si.name
        WHERE si.docstatus = 1 
          AND si.villa IS NOT NULL
    """, filters, as_dict=1)

    return process_data_by_villa(sales_invoices, "si_amount", "si_tax_rate")

def fetch_purchase_invoice_data(filters):
    if not frappe.db.has_column("Purchase Invoice Item", "villa"):
        return []
    purchase_invoices = frappe.db.sql("""
        SELECT 
            pii.villa,
            pi.posting_date AS pi_date,
            pii.expense_account AS account,
            pii.amount AS pi_amount,
            ptc.rate AS pi_tax_rate
        FROM `tabPurchase Invoice Item` pii
        JOIN `tabPurchase Invoice` pi ON pii.parent = pi.name
        LEFT JOIN `tabPurchase Taxes and Charges` ptc ON ptc.parent = pi.name
        WHERE pi.docstatus = 1 AND pii.villa IS NOT NULL
    """, filters, as_dict=1)

    return process_data_by_villa(purchase_invoices, "pi_amount", "pi_tax_rate")

def fetch_expense_claim_data(filters):
    if not (
        frappe.db.table_exists("Expense Claim Detail")
        and frappe.db.table_exists("Expense Claim")
        and frappe.db.has_column("Expense Claim Detail", "villa")
    ):
        return []
    expense_claims = frappe.db.sql("""
        SELECT 
            ecd.villa,
            ec.posting_date AS ec_date,
            ecd.default_account AS account,
            ecd.amount AS ec_amount
        FROM `tabExpense Claim Detail` ecd
        JOIN `tabExpense Claim` ec ON ecd.parent = ec.name
        WHERE ec.docstatus = 1 AND ecd.villa IS NOT NULL
    """, filters, as_dict=1)

    return process_data_by_villa(expense_claims, "ec_amount")

def fetch_journal_entry_data(filters):
    if not frappe.db.has_column("Journal Entry Account", "villa"):
        return []
    journal_entries = frappe.db.sql("""
        SELECT 
            jed.villa,
            je.posting_date AS je_date,
            jed.account AS account,
            jed.debit - jed.credit AS je_amount
        FROM `tabJournal Entry Account` jed
        JOIN `tabJournal Entry` je ON jed.parent = je.name
        WHERE je.docstatus = 1 AND jed.villa IS NOT NULL
    """, filters, as_dict=1)

    return process_data_by_villa(journal_entries, "je_amount")

def process_data_by_villa(entries, amount_field, tax_rate_field=None):
    processed_entries = []
    for entry in entries:
        villas = entry["villa"].split(",")
        per_villa_amount = flt(entry[amount_field]) / len(villas)
        per_villa_tax_amount = 0
        per_villa_net_amount = per_villa_amount

        if tax_rate_field and tax_rate_field in entry:
            per_villa_tax_amount = (per_villa_amount * flt(entry[tax_rate_field]) / 100)
            per_villa_net_amount = per_villa_amount - per_villa_tax_amount

        for villa in villas:
            processed_entry = entry.copy()
            processed_entry["villa"] = villa.strip()
            processed_entry[amount_field] = per_villa_amount
            processed_entry[f"{amount_field}_tax_amount"] = per_villa_tax_amount
            processed_entry[f"{amount_field}_net_amount"] = per_villa_net_amount
            processed_entries.append(processed_entry)
    return processed_entries

def organize_data_by_villa(*data_lists):
    villa_data = {}
    for data_list in data_lists:
        for entry in data_list:
            villa = entry.pop("villa")
            villa_data.setdefault(villa, []).append(entry)
    return villa_data

def calculate_totals(transactions):
    total_row = {
        "si_amount": 0,
        "si_tax_amount": 0,
        "si_net_amount": 0,
        "pi_amount": 0,
        "pi_tax_amount": 0,
        "pi_net_amount": 0,
        "ec_amount": 0,
        "je_amount": 0,
    }
    for transaction in transactions:
        for key in total_row.keys():
            total_row[key] += flt(transaction.get(key, 0))
    return total_row
