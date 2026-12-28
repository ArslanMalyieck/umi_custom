import frappe
from frappe.utils import flt

def execute(filters=None):
    filters = frappe._dict(filters or {})
    data = []

    if filters.get("from_fiscal_year"):
        filters.from_date = frappe.db.get_value("Fiscal Year", filters.from_fiscal_year, "year_start_date")
    if filters.get("to_fiscal_year"):
        filters.to_date = frappe.db.get_value("Fiscal Year", filters.to_fiscal_year, "year_end_date")

    conditions = ["gle.posting_date BETWEEN %(from_date)s AND %(to_date)s"]
    if filters.company:
        conditions.append("gle.company = %(company)s")
    if filters.finance_book:
        conditions.append("gle.finance_book = %(finance_book)s")
    if filters.cost_center:
        conditions.append("gle.cost_center = %(cost_center)s")
    if filters.project:
        conditions.append("gle.project = %(project)s")

    where = " AND ".join(conditions)

    gl_entries = frappe.db.sql(f"""
        SELECT 
            gle.account,
            acc.account_name,
            acc.root_type,
            SUM(gle.credit - gle.debit) AS amount
        FROM `tabGL Entry` gle
        LEFT JOIN `tabAccount` acc ON gle.account = acc.name
        WHERE gle.docstatus = 1 AND {where}
        GROUP BY gle.account
    """, filters, as_dict=True)

    # Totals
    total_sales = total_cost = admin_expense = other_income = zakat = other_comp_income = 0

    materials = labor = overhead = 0
    admin_expenses = {
        "Bank Charge": 0,
        "Shipment Expense": 0,
        "Incentives": 0,
        "Car": 0,
        "Salaries & Commissions": 0,
        "Renewal": 0,
        "Insurance": 0,
        "Repair & Maintenance": 0,
        "Office Expense": 0,
        "Travel Expense": 0,
        "Tools": 0
    }

    for entry in gl_entries:
        account = entry.account.lower()
        amt = flt(entry.amount)

        if "sales" in account or "revenue" in account:
            total_sales += amt
        elif "material" in account:
            materials += abs(amt)
            total_cost += abs(amt)
        elif "labor" in account:
            labor += abs(amt)
            total_cost += abs(amt)
        elif "overhead" in account:
            overhead += abs(amt)
            total_cost += abs(amt)
        elif "cost of goods sold" in account or "project cost" in account:
            total_cost += abs(amt)
        elif "other income" in account:
            other_income += amt
        elif "zakat" in account:
            zakat += abs(amt)
        elif "other comp" in account:
            other_comp_income += amt
        else:
            # Check if account matches any known G&A expense
            for key in admin_expenses:
                if key.lower() in account:
                    admin_expenses[key] += abs(amt)
                    admin_expense += abs(amt)
                    break

    # Derived
    gross_margin = total_sales - total_cost
    net_operating_income = gross_margin - admin_expense
    loss_before_tax = net_operating_income + other_income
    net_income = loss_before_tax - zakat
    total_comprehensive_income = net_income + other_comp_income

    def pct(val):
        return f"{round((val / total_sales * 100), 1) if total_sales else 0}%"

    def row(label="", amount="", percent=""):
        return [label or "", amount or "", percent or ""]

    INDENT = "  "  # Two spaces for indentation

    data.extend([
        row("Profit and Loss"),
        row(),
        row("Sales", total_sales, pct(total_sales)),
        row("Less:"),
        row(f"{INDENT}Materials", materials, pct(materials)),
        row(f"{INDENT}Labor", labor, pct(labor)),
        row(f"{INDENT}Overhead", overhead, pct(overhead)),
        row("→ Total Project Cost", total_cost, pct(total_cost)),
        row("Gross Margin", gross_margin, pct(gross_margin)),
        row(),
        row("General and Administrative Expenses"),
    ])

    for label in admin_expenses:
        value = admin_expenses[label]
        if value:
            data.append(row(f"{INDENT}{label}", value, pct(value)))

    data.extend([
        row("→ Total General and Administration Expense", admin_expense, pct(admin_expense)),
        row(),
        row("Net Income from Operations", net_operating_income, pct(net_operating_income)),
        row("Other Income", other_income, pct(other_income)),
        row("Loss before tax", loss_before_tax, pct(loss_before_tax)),
        row("Zakat", zakat, pct(zakat)),
        row(),
        row("Net Income (Loss) for the period", net_income, pct(net_income)),
        row(),
        row("Other Comprehensive Income"),
        row(f"{INDENT}Not to be reclassified...", "", ""),
        row("→ Total Other Comprehensive Income", other_comp_income, pct(other_comp_income)),
        row("Total Comprehensive Income", total_comprehensive_income, pct(total_comprehensive_income)),
    ])

    return get_columns(), data


def get_columns():
    return [
        {"label": "Particulars", "fieldname": "particular", "fieldtype": "Data", "width": 400},
        {"label": "Amount (SAR)", "fieldname": "amount", "fieldtype": "Currency", "width": 180},
        {"label": "Percentage", "fieldname": "percentage", "fieldtype": "Data", "width": 100}
    ]
