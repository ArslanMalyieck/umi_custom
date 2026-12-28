// Copyright (c) 2024, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt
/* eslint-disable */

frappe.query_reports["Test Report"] = {
	"filters": [
        {
            "fieldname": "invoice_name",
            "label": __("Invoice Name"),
            "fieldtype": "Link",
            "options": "Sales Invoice",
            "default": frappe.route_options ? frappe.route_options["invoice_name"] : ""
        },
		{
            "fieldname": "from_date",
            "label": "From Date",
            "fieldtype": "Date",
            "default": "2024-01-01"
        },
        {
            "fieldname": "to_date",
            "label": "To Date",
            "fieldtype": "Date",
            "default": "2024-12-31"
        },
        {
            "fieldname": "customer",
            "label": "Customer",
            "fieldtype": "Link",
            "options": "Customer"
        },
        {
            "fieldname": "invoice_type",
            "label": "Invoice Type",
            "fieldtype": "Select",
            "options": ["","Rental Invoice", "Service Invoice", "Utility Invoice"]  // replace with actual options
            
        },
        {
            "fieldname": "villa_no",
            "label": "Villa No",
            "fieldtype": "Data",
        },
        {
            "fieldname": "status",
            "label": "Status",
            "fieldtype": "Select",
            "options": ["","Draft", "Submitted", "Cancelled", "Paid", "Unpaid", "Partially Paid", "Overdue"]
        }
	]
};
