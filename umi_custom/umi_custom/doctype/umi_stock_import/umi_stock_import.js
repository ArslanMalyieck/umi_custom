// Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.ui.form.on("UMI Stock Import", {
	 refresh(frm) {
        // if (!frm.is_new()) {
            frm.add_custom_button('Run Import', () => {
                frappe.call({
                    method: 'erpnext.buying.doctype.umi_stock_import.umi_stock_import.import_from_file',
                    args: { docname: frm.doc.name },
                    freeze: true,
                    freeze_message: __('Importing stock and landed cost...'),
                    callback: (r) => {
                        if (r.message) {
                            frappe.msgprint({
                                title: __('Import Completed'),
                                message: `<pre>${JSON.stringify(r.message, null, 2)}</pre>`,
                                indicator: 'green'
                            });
                            frm.reload_doc();
                        }
                    }
                });
            });
        // }
    }
});
