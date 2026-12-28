// Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.query_reports["Raw Material Landed Cost Breakdown"] = {
	filters: [
    { fieldname: "from_date", label: "From Date", fieldtype: "Date" },
    { fieldname: "to_date", label: "To Date", fieldtype: "Date" },
    { fieldname: "item_code", label: "Item", fieldtype: "Link", options: "Item" },
    { fieldname: "top_n_heads", label: "Keep Top N Expense Heads (0=All)", fieldtype: "Int", default: 0 },
    { fieldname: "show_per_qty", label: "Show Per-Qty Columns", fieldtype: "Check", default: 1 },
    { fieldname: "show_pr_rows", label: "Show PR-based view", fieldtype: "Check", default: 0 } // 👈 NEW
  ]
};
