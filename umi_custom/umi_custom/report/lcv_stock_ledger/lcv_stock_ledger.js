// Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.query_reports["LCV Stock Ledger"] = {
	filters: [
    {
      fieldname: "company",
      label: "Company",
      fieldtype: "Link",
      options: "Company",
      reqd: 1,
      default: frappe.defaults.get_default("company"),
    },
    {
      fieldname: "from_date",
      label: "From Date",
      fieldtype: "Date",
      reqd: 1,
      default: frappe.datetime.add_months(frappe.datetime.get_today(), -1),
    },
    {
      fieldname: "to_date",
      label: "To Date",
      fieldtype: "Date",
      reqd: 1,
      default: frappe.datetime.get_today(),
    },
    {
      fieldname: "item_code",
      label: "Item",
      fieldtype: "Link",
      options: "Item",
    },
    {
      fieldname: "warehouse",
      label: "Warehouse",
      fieldtype: "Link",
      options: "Warehouse",
    },
    {
      fieldname: "voucher_type",
      label: "Voucher Type",
      fieldtype: "Select",
      options: ["", "Purchase Receipt", "Purchase Invoice", "Stock Entry", "Delivery Note", "Sales Invoice", "Stock Reconciliation"].join("\n"),
    },
    {
      fieldname: "include_cancelled",
      label: "Include Cancelled",
      fieldtype: "Check",
      default: 0,
    },
    {
      fieldname: "group_by_voucher",
      label: "Group by Voucher",
      fieldtype: "Check",
      default: 0,
    }
  ],
  formatter: function (value, row, column, data, default_formatter) {
    // subtle highlight for receipt/issue
    value = default_formatter(value, row, column, data);
    if (!data) return value;

    if (column.fieldname === "actual_qty") {
      if (data.actual_qty > 0) {
        value = `<span style="font-weight:600;">${value}</span>`;
      }
    }
    return value;
  }
};

