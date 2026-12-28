// Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.ui.form.on("Cash Flow Mapper", {
	// refresh(frm) {

	// },
    load_data: function(frm) {
        frappe.call({
            method: "erpnext.accounts.doctype.cash_flow_mapper.cash_flow_mapper.load_data",
            args: { docname: frm.doc.name },
            callback: function(r) {
                frm.reload_doc();
            }
        });
    },
    replace_data: function(frm) {
        frappe.call({
            method: "erpnext.accounts.doctype.cash_flow_mapper.cash_flow_mapper.replace_data",
            args: { docname: frm.doc.name },
            callback: function(r) {
                frm.reload_doc();
            }
        });
    }
});
