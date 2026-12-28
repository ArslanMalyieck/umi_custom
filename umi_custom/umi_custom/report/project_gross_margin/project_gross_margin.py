import frappe
from frappe.utils import flt

def execute(filters=None):
    filters = filters or {}
    sql_filters = {
        "sales": "%Sales%",
        "materials": "%Materials%",
        "labor": "%Labor%",
        "overhead": "%Overhead%",
        "from_date": filters.get("from_date"),
        "to_date": filters.get("to_date"),
        "project": filters.get("project"),
        "company": filters.get("company"),
        "cost_center": filters.get("cost_center")
    }

    conditions = []
    if filters.get("from_date"):
        conditions.append("posting_date >= %(from_date)s")
    if filters.get("to_date"):
        conditions.append("posting_date <= %(to_date)s")
    if filters.get("project"):
        conditions.append("project = %(project)s")
    if filters.get("company"):
        conditions.append("company = %(company)s")
    if filters.get("cost_center"):
        conditions.append("cost_center = %(cost_center)s")

    where_clause = " AND ".join(conditions)
    if where_clause:
        where_clause = "WHERE " + where_clause

    entries = frappe.db.sql(f"""
        SELECT 
            project,
            company,
            cost_center,
            SUM(CASE WHEN account LIKE %(sales)s THEN credit - debit ELSE 0 END) AS sales,
            SUM(CASE WHEN account LIKE %(materials)s THEN debit - credit ELSE 0 END) AS materials,
            SUM(CASE WHEN account LIKE %(labor)s THEN debit - credit ELSE 0 END) AS labor,
            SUM(CASE WHEN account LIKE %(overhead)s THEN debit - credit ELSE 0 END) AS overhead
        FROM `tabGL Entry`
        {where_clause}
        GROUP BY project, company, cost_center
        HAVING
            SUM(CASE WHEN account LIKE %(sales)s THEN credit - debit ELSE 0 END) != 0
            OR SUM(CASE WHEN account LIKE %(materials)s THEN debit - credit ELSE 0 END) != 0
            OR SUM(CASE WHEN account LIKE %(labor)s THEN debit - credit ELSE 0 END) != 0
            OR SUM(CASE WHEN account LIKE %(overhead)s THEN debit - credit ELSE 0 END) != 0
        ORDER BY project
    """, sql_filters, as_dict=True)

    data = []
    for row in entries:
        total_cost = flt(row.materials) + flt(row.labor) + flt(row.overhead)
        gross_margin = flt(row.sales) - total_cost
        data.append([
            row.project,
            row.company,
            row.cost_center,
            flt(row.sales),
            flt(row.materials),
            flt(row.labor),
            flt(row.overhead),
            total_cost,
            gross_margin
        ])

    return get_columns(), data

def get_columns():
    return [
        {"label": "Project", "fieldname": "project", "fieldtype": "Data", "width": 160},
        {"label": "Company", "fieldname": "company", "fieldtype": "Data", "width": 140},
        {"label": "Cost Center", "fieldname": "cost_center", "fieldtype": "Data", "width": 140},
        {"label": "Sales", "fieldname": "sales", "fieldtype": "Currency", "width": 120},
        {"label": "Materials", "fieldname": "materials", "fieldtype": "Currency", "width": 120},
        {"label": "Labor", "fieldname": "labor", "fieldtype": "Currency", "width": 120},
        {"label": "Overhead", "fieldname": "overhead", "fieldtype": "Currency", "width": 120},
        {"label": "Total Project Cost", "fieldname": "total_cost", "fieldtype": "Currency", "width": 150},
        {"label": "Gross Margin", "fieldname": "gross_margin", "fieldtype": "Currency", "width": 150},
    ]
