// Copyright (c) 2025, Frappe Technologies Pvt. Ltd.
// For license information, please see license.txt

frappe.query_reports["Detailed Cash Flow"] = $.extend(erpnext.financial_statements, {
	name_field: "section",
	parent_field: "parent_section",
});

erpnext.utils.add_dimensions("Detailed Cash Flow", 10);

// Remove Presentation Currency filter
frappe.query_reports["Detailed Cash Flow"]["filters"].splice(8, 1);

// Add custom filter for default finance book entries
frappe.query_reports["Detailed Cash Flow"]["filters"].push({
	fieldname: "include_default_book_entries",
	label: __("Include Default FB Entries"),
	fieldtype: "Check",
	default: 1,
});

// ---------------------------------------------------------------------
// 🔧 FIX: Preserve filters (Company + Date Range) when drilling to GL
// ---------------------------------------------------------------------
frappe.query_reports["Detailed Cash Flow"].onload_post_render = function (report) {
	// listen for any click on GL drill links
	report.$report_view.on("click", "a[data-report-name='General Ledger']", function (e) {
		e.preventDefault();

		let data = $(this).attr("data-filters");
		let filters = {};

		try {
			filters = JSON.parse(data || "{}");
		} catch (err) {
			console.warn("Error parsing filters:", err);
		}

		// fetch current filter values from the parent report
		const company = frappe.query_report.get_filter_value("company");
		const from_date = frappe.query_report.get_filter_value("from_date");
		const to_date = frappe.query_report.get_filter_value("to_date");

		// ✅ force override or inject them
		filters.company = company;
		filters.from_date = from_date;
		filters.to_date = to_date;

		// clear possible invalid date keys
		delete filters["period_start_date"];
		delete filters["period_end_date"];

		console.log("🔍 Final filters for GL:", filters);

		// redirect to General Ledger with corrected filters
		frappe.set_route("query-report", "General Ledger", filters);
	});
};
