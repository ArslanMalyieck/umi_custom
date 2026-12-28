// Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.query_reports["Cash And Bank"] = {
	filters: [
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
			default: frappe.datetime.add_months(frappe.datetime.get_today(), -1),
			reqd: 1,
			width: "60px",
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			default: frappe.datetime.get_today(),
			reqd: 1,
			width: "60px",
		},
		{
			fieldname: "account",
			label: __("Account"),
			fieldtype: "MultiSelectList",
			options: "Account",
			get_data: function (txt) {
				return frappe.db.get_link_options("Account", txt, {
					company: frappe.query_report.get_filter_value("company"),
					account_type: ["in", ["Bank", "Cash"]],
					is_group: 0
				});
			},
		},
		{
			fieldname: "cost_center",
			label: __("Cost Center"),
			fieldtype: "MultiSelectList",
			get_data: function (txt) {
				return frappe.db.get_link_options("Cost Center", txt, {
					company: frappe.query_report.get_filter_value("company"),
				});
			},
		},
		{
			fieldname: "show_cancelled_entries",
			label: __("Show Cancelled Entries"),
			fieldtype: "Check",
		},
	],
	formatter: function(value, row, column, data, default_formatter) {
        value = default_formatter(value, row, column, data);

        if (data && data[Object.keys(data)[0]] === "Sub-Total Cash in Bank" || data[Object.keys(data)[0]] === "Sub-Total Cash on Hand") {
            value = `<span style="color: green; font-weight: bold;font-size: 16px;">${value}</span>`;
        }

		if (data[Object.keys(data)[0]] === "Account Sub-Total") {
            value = `<span style="color: blue; font-weight: bold;font-size: 15px;">${value}</span>`;
        }

		if (data && data[Object.keys(data)[0]] === "Cash and cash equivalents") {
            value = `<span style="color:rgb(137, 5, 203); font-weight: bold;font-size: 16px;">${value}</span>`;
        }

        return value;
    }
};

