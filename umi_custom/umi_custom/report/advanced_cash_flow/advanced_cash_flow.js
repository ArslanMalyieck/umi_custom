/* Advanced Cash Flow - Client Script */
frappe.query_reports["Advanced Cash Flow"] = {
    "filters": [
        { "fieldname":"company","label":"Company","fieldtype":"Link","options":"Company","reqd":1 },
        { "fieldname":"from_date","label":"From Date","fieldtype":"Date","reqd":1 },
        { "fieldname":"to_date","label":"To Date","fieldtype":"Date","reqd":1 },
        { "fieldname":"cost_center","label":"Cost Center","fieldtype":"Link","options":"Cost Center" },
        { "fieldname":"currency","label":"Currency","fieldtype":"Link","options":"Currency" },
        { "fieldname":"method","label":"Presentation","fieldtype":"Select","options":"\nIndirect\nDirect","default":"Indirect" },
        { "fieldname":"include_opening","label":"Include Opening Entries","fieldtype":"Check" },
        { 
            "fieldname":"mapping_csv_path",
            "label":"Mapping CSV (server path)",
            "fieldtype":"Data",
            "default":"/home/frappe/frappe-umi/sites/united.metadaftr.com/private/files/cashflow_account_mapping_template.csv",
            "read_only": 1
        }
    ],

    onload: function(report) {
        // Set default date filters to previous year
        let today = frappe.datetime.get_today();
        let current_year = frappe.datetime.str_to_obj(today).getFullYear();
        let prev_year_start = frappe.datetime.obj_to_str(new Date(current_year - 1, 0, 1));
        let prev_year_end = frappe.datetime.obj_to_str(new Date(current_year - 1, 11, 31));
        report.set_filter_value("from_date", prev_year_start);
        report.set_filter_value("to_date", prev_year_end);
    },

    formatter(value, row, column, data, default_formatter) {
        if (data && data.is_group) {
            value = default_formatter(value, row, column, data);
            return `<span style="font-weight:600;">${value}</span>`;
        }

        if (column.fieldname === "amount") {
            const currency = frappe.query_report.get_filter_value("currency") || undefined;
            const num = (data && typeof data.amount === "number") ? data.amount : 0;
            let out = frappe.format(num, { fieldtype: "Currency", options: currency });
            if (num < 0) out = `<span class="text-danger">${out}</span>`;
            return out;
        }

        return default_formatter(value, row, column, data);
    },

    // ✅ Round chart values to 2 decimals
    get_chart_data: function(columns, result) {
        let chart_data = frappe.query_reports["Advanced Cash Flow"].get_chart_data_orig(columns, result);
        if (chart_data && chart_data.data && chart_data.data.datasets) {
            chart_data.data.datasets.forEach(ds => {
                ds.values = ds.values.map(v => (typeof v === "number" ? +(v.toFixed(2)) : v));
            });
        }
        return chart_data;
    }
};

// Keep original ERPNext get_chart_data (if defined)
if (!frappe.query_reports["Advanced Cash Flow"].get_chart_data_orig && frappe.query_reports["Advanced Cash Flow"].get_chart_data) {
    frappe.query_reports["Advanced Cash Flow"].get_chart_data_orig = frappe.query_reports["Advanced Cash Flow"].get_chart_data;
}
