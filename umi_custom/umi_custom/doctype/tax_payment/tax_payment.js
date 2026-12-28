frappe.ui.form.on("Tax Payment", {
    refresh: function(frm) {
        if (!frm.doc.__islocal && frm.doc.docstatus === 1) {
            // ✅ Button to view GL Entries
            frm.add_custom_button(__("General Ledger"), function() {
                frappe.route_options = {
                    voucher_no: frm.doc.name,
                    voucher_type: "Tax Payment"
                };
                frappe.set_route("query-report", "General Ledger");
            }, __("View"));
        }
    },

    onload: function(frm) {
        if (!frm.doc.company) {
            frm.set_value("company", frappe.defaults.get_default("company"));
        }
        // ✅ Apply filters to accounts
        frm.set_query("tax_account", function() {
            return {
                filters: {
                    account_type: ["in", ["Tax", "Payable"]],
                    is_group: 0,
                    company: frm.doc.company
                }
            };
        });

        frm.set_query("bank_cash_account", function() {
            return {
                filters: {
                    account_type: ["in", ["Bank", "Cash"]],
                    is_group: 0,
                    company: frm.doc.company
                }
            };
        });

        frm.set_query("mode_of_payment", function() {
            return {
                filters: {
                    company: frm.doc.company
                }
            };
        });
    },

    company: function(frm) {
        // Clear linked fields if company is changed
        frm.set_value("tax_account", "");
        frm.set_value("bank_cash_account", "");
        frm.set_value("mode_of_payment", "");
    },

    tax_account: function(frm) {
        if (frm.doc.tax_account) {
            // ✅ Fetch current balance of selected Tax Account
            frappe.call({
                method: "erpnext.accounts.utils.get_balance_on",
                args: {
                    account: frm.doc.tax_account,
                    date: frm.doc.payment_date || frappe.datetime.get_today(),
                    company: frm.doc.company
                },
                callback: function(r) {
                    if (r.message !== undefined) {
                        frappe.msgprint(__("Current Balance of {0}: {1}", [
                            frm.doc.tax_account, format_currency(r.message)
                        ]));
                    }
                }
            });
        }
    },

    mode_of_payment: function(frm) {
        if (frm.doc.mode_of_payment && frm.doc.company) {
            // ✅ Auto-fetch default account from Mode of Payment
            frappe.call({
                method: "erpnext.accounts.doctype.tax_payment.tax_payment.get_payment_mode_account_safe",
                args: {
                    mode_of_payment: frm.doc.mode_of_payment,
                    company: frm.doc.company
                },
                callback: function(r) {
                    if(r.message) {
                        frm.set_value("bank_cash_account", r.message);
                    }
                }
            });

        }
    },

    validate: function(frm) {
        // ✅ Mandatory field checks
        if (!frm.doc.tax_type) {
            frappe.throw("Please select Tax Type.");
        }
        if (!frm.doc.tax_account) {
            frappe.throw("Please select Tax Account.");
        }
        if (!frm.doc.amount || frm.doc.amount <= 0) {
            frappe.throw("Amount must be greater than zero.");
        }
        if (!frm.doc.mode_of_payment) {
            frappe.throw("Please select Mode of Payment.");
        }
        if (!frm.doc.bank_cash_account) {
            frappe.throw("Please select Bank or Cash Account.");
        }
        if (frm.doc.from_date && frm.doc.to_date && frm.doc.from_date > frm.doc.to_date) {
            frappe.throw("From Date cannot be after To Date.");
        }
    }
});
