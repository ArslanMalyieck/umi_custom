// Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.query_reports["UMI VAT Summery"] = {
"filters": [
        {
            fieldname: "company",
            label: __("Company"),
            fieldtype: "Link",
            options: "Company",
            default: frappe.defaults.get_user_default("Company"),
            reqd: 1,
        },
        {
            fieldname: "from_date",
            label: __("From Date"),
            fieldtype: "Date",
            reqd: 1,
            default: frappe.datetime.add_months(frappe.datetime.get_today(), -1)
        },
        {
            fieldname: "to_date",
            label: __("To Date"),
            fieldtype: "Date",
            reqd: 1,
            default: frappe.datetime.get_today()
        },
        {
            fieldname: "account",
            label: __("VAT Accounts"),
            fieldtype: "MultiSelectList",
            options: "Account",
            get_data: function (txt) {
                return frappe.db.get_link_options("Account", txt, {
                    company: frappe.query_report.get_filter_value("company"),
                });
            },
        },
        // optional: add a toggle to include/exclude JV adjustments
         {
            "fieldname": "include_journal_vouchers",
            "label": __("Include Journal Vouchers"),
            "fieldtype": "Check",
            "default": 1
        }
    ],
};
