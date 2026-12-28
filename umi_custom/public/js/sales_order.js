frappe.ui.form.on("Sales Order", {
	agreement_amount(frm) {
		if (frm.doc.conversion_rate && frm.doc.agreement_amount) {
			let base_value = frm.doc.agreement_amount * frm.doc.conversion_rate;
			frm.set_value("agreement_amount_in_company_currency", base_value);
		}
	},

	agreement_amount_in_company_currency(frm) {
		if (frm.doc.conversion_rate && frm.doc.agreement_amount_in_company_currency) {
			let foreign_value = frm.doc.agreement_amount_in_company_currency / frm.doc.conversion_rate;
			frm.set_value("agreement_amount", foreign_value);
		}
	},

	conversion_rate(frm) {
		if (frm.doc.agreement_amount) {
			let base_value = frm.doc.agreement_amount * frm.doc.conversion_rate;
			frm.set_value("agreement_amount_in_company_currency", base_value);
		} else if (frm.doc.agreement_amount_in_company_currency) {
			let foreign_value = frm.doc.agreement_amount_in_company_currency / frm.doc.conversion_rate;
			frm.set_value("agreement_amount", foreign_value);
		}
	},
});
