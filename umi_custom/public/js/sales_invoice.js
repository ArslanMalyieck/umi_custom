frappe.ui.form.on("Sales Invoice", {
	refresh: function (frm) {
		frm.add_custom_button(__("Attach QR Code"), function () {
			frappe.call({
				method: "umi_custom.overrides.sales_invoice.create_qr_code",
				args: {
					name: frm.doc.name,
				},
				callback: function (r) {
					if (r.message) {
						frappe.msgprint(__("QR Code has been attached successfully."));
						frm.reload_doc();
					}
				},
			});
		});
	},
});
