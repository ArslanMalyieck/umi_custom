frappe.query_reports["Income Statement"] = {
    filters: [
        {
            fieldname: "company",
            label: "Company",
            fieldtype: "Link",
            options: "Company",
            reqd: 1
        },
        {
            fieldname: "finance_book",
            label: "Finance Book",
            fieldtype: "Link",
            options: "Finance Book"
        },
        {
            fieldname: "from_fiscal_year",
            label: "From Fiscal Year",
            fieldtype: "Link",
            options: "Fiscal Year",
            reqd: 1
        },
        {
            fieldname: "to_fiscal_year",
            label: "To Fiscal Year",
            fieldtype: "Link",
            options: "Fiscal Year",
            reqd: 1
        },
        {
            fieldname: "cost_center",
            label: "Cost Center",
            fieldtype: "Link",
            options: "Cost Center"
        },
        {
            fieldname: "project",
            label: "Project",
            fieldtype: "Link",
            options: "Project"
        },
        {
            fieldname: "presentation_currency",
            label: "Currency",
            fieldtype: "Link",
            options: "Currency"
        },
        {
            fieldname: "accumulated_values",
            label: "Accumulated Values",
            fieldtype: "Check",
            default: 1
        },
        {
            fieldname: "include_default_fb_entries",
            label: "Include Default FB Entries",
            fieldtype: "Check",
            default: 1
        }
    ]
};
