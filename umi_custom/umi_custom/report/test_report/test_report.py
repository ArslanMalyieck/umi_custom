import frappe
from frappe.utils import today, getdate

def execute(filters=None):
    columns = get_columns()
    data = get_data(filters)
    return columns, data

def get_columns():
    return [
        {"label": "Customer Name", "fieldname": "customer_name", "fieldtype": "Data", "width": 150},
        {"label": "Invoice Number", "fieldname": "invoice_number", "fieldtype": "Link", "options": "Sales Invoice", "width": 150},
        {"label": "Invoice Type", "fieldname": "invoice_type", "fieldtype": "Data", "width": 120},
        {"label": "Villa No", "fieldname": "villa_no", "fieldtype": "Data", "width": 120},
        {"label": "Invoice Date", "fieldname": "invoice_date", "fieldtype": "Date", "width": 120},
        {"label": "Total Amount", "fieldname": "total_amount", "fieldtype": "Currency", "width": 120},
        {"label": "Paid Amount", "fieldname": "paid_amount", "fieldtype": "Currency", "width": 120},
        {"label": "Remaining Balance", "fieldname": "remaining_balance", "fieldtype": "Currency", "width": 120},
        {"label": "Payment Method", "fieldname": "payment_method", "fieldtype": "Data", "width": 150},
        {"label": "Payment Date", "fieldname": "payment_date", "fieldtype": "Date", "width": 120},
        {"label": "Status", "fieldname": "status", "fieldtype": "Data", "width": 100},
    ]

def get_data(filters):
    conditions = ""

    if filters.get("from_date"):
        conditions += " AND si.posting_date >= %(from_date)s"
    if filters.get("to_date"):
        conditions += " AND si.posting_date <= %(to_date)s"
    if filters.get("customer"):
        conditions += " AND si.customer = %(customer)s"
    if filters.get("invoice_type"):
        conditions += " AND si.invoice_type = %(invoice_type)s"
    if filters.get("villa_no"):
        conditions += " AND si.villa = %(villa_no)s"
    if filters.get("invoice_name"):
        conditions += " AND si.name = %(invoice_name)s"
    
    # Adjust status condition to work with docstatus values
    if filters.get("status"):
        status_map = {
            "Draft": 0,
            "Submitted": 1,
            "Cancelled": 2,
            "Paid": 1,  # Assuming Paid corresponds to Submitted
            "Partially Paid": 1,  # Assuming Partially Paid also corresponds to Submitted
            "Unpaid": 1,  # Assuming Unpaid corresponds to Submitted
            # Add more mappings if necessary
        }
        # Add condition based on docstatus mapping
        docstatus_value = status_map.get(filters["status"])
        if docstatus_value is not None:
            conditions += f" AND si.docstatus = {docstatus_value}"

    data = frappe.db.sql(f"""
        SELECT
            si.customer AS customer_name,
            si.name AS invoice_number,
            si.invoice_type,
            si.villa AS villa_no,
            si.posting_date AS invoice_date,
            si.grand_total AS total_amount,
            per.allocated_amount AS paid_amount,
            si.outstanding_amount AS remaining_balance,
            pe.mode_of_payment AS payment_method,
            pe.posting_date AS payment_date,
            si.docstatus AS docstatus,
            si.due_date
        FROM
            `tabSales Invoice` si
        LEFT JOIN `tabPayment Entry Reference` per
            ON si.name = per.reference_name
        LEFT JOIN `tabPayment Entry` pe
            ON per.parent = pe.name
        WHERE
            si.docstatus != 2  -- This filters out cancelled invoices
            {conditions}
    """, filters, as_dict=1)

    # Map docstatus to custom status labels
    for entry in data:
        entry['status'] = map_status(entry['docstatus'], entry['remaining_balance'], entry['paid_amount'], entry.get('due_date'))
    
    return data

def map_status(docstatus, remaining_balance, paid_amount, due_date):
    remaining_balance = remaining_balance if remaining_balance is not None else 0
    paid_amount = paid_amount if paid_amount is not None else 0
    current_date = getdate(today())  # Convert current date to datetime.date format

    if docstatus == 0:  # Draft
        return "Draft"
    elif docstatus == 1:  # Submitted
        if remaining_balance == 0:
            return "Paid"
        elif remaining_balance > 0 and paid_amount > 0:
            # Check for overdue
            if due_date and getdate(due_date) < current_date:
                return "Overdue"
            return "Partially Paid"
        else:
            # Check for overdue
            if due_date and getdate(due_date) < current_date:
                return "Overdue"
            return "Unpaid"
    elif docstatus == 2:  # Cancelled
        return "Cancelled"
    else:
        return "Unknown"
