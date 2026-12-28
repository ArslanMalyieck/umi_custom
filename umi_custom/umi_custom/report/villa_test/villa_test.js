// Copyright (c) 2024, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.query_reports["Villa Test"] = {
	"filters": [
				{
					fieldname: "account",
					label: __("Account"),
					fieldtype: "Link",
					options: "Account",
					width: "80",
					// reqd: 1,
				},
				{
					fieldname: "villa",
					label: __("Villa"),
					fieldtype: "Data",
					width: "80",
					// reqd: 1,
				},
				{
					fieldname: "from_date",
					label: __("From Date"),
					fieldtype: "Date",
					default: frappe.datetime.month_start(),
					reqd: 1,
				},
				{
					fieldname: "to_date",
					label: __("To Date"),
					fieldtype: "Date",
					default: frappe.datetime.month_end(),
					reqd: 1,
				},
			],
		
			onload: function (report) {
				report.page.add_inner_button(__('Expand All'), () => expandCollapseSections(true));
				report.page.add_inner_button(__('Collapse All'), () => expandCollapseSections(false));
		
				// Collapse and expand functions
				function expandCollapseSections(expand) {
					$('tr.villa-section').each(function () {
						const row = $(this);
						const nextRow = row.nextUntil('tr.villa-section');
						if (expand) {
							row.find(".villa-toggle").text("▼");
							nextRow.show();
						} else {
							row.find(".villa-toggle").text("▶");
							nextRow.hide();
						}
					});
				}
			},
		
			formatter: function (value, row, column, data, default_formatter) {
				if (data.is_header) {
					return `<b><span class="villa-toggle" style="cursor: pointer;">▶</span> ${value}</b>`;
				}
				return default_formatter(value, row, column, data);
			},
		
			// Custom script to make sections collapsible by clicking on the villa header rows
			onload_post_render: function (report) {
				$('body').on('click', '.villa-toggle', function () {
					const row = $(this).closest('tr');
					const nextRow = row.nextUntil('tr.villa-section');
					if ($(this).text() === "▶") {
						$(this).text("▼");
						nextRow.show();
					} else {
						$(this).text("▶");
						nextRow.hide();
					}
				});
			},
		
			get_data: function (report) {
				const villa_data = {};
				
				// Placeholder: Backend function call to fetch data
				frappe.call({
					method: "path.to.your.python.script",  // Replace with your Python report script path
					args: {
						filters: report.get_values()
					},
					callback: function (r) {
						if (r.message) {
							villa_data = r.message;
							report.display_data(villa_data);
						}
					}
				});
			},
		
			display_data: function (villa_data) {
				// Process and render the rows with collapsible villa sections and totals
				const rows = [];
				villa_data.forEach(villa => {
					rows.push({
						is_header: 1,
						villa: villa.villa,
						transaction_type: "Villa",
						indent: 0
					});
		
					villa.transactions.forEach(transaction => {
						rows.push(transaction);
					});
		
					// Add total row for each villa
					rows.push({
						villa: villa.villa,
						transaction_type: "Total",
						indent: 1,
						...villa.totals  // Assuming `villa.totals` is calculated in the backend
					});
				});
		
				report.data = rows;
				report.refresh();
			}
		};
		