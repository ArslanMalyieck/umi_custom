# Copyright (c) 2025, Frappe Technologies Pvt. Ltd.
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe.utils import flt, getdate
from erpnext.accounts.general_ledger import make_gl_entries


class TaxPayment(Document):
	# begin: auto-generated types
	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		amended_from: DF.Link | None
		amount: DF.Currency
		bank_cash_account: DF.Link | None
		from_date: DF.Date | None
		mode_of_payment: DF.Link | None
		payment_date: DF.Date | None
		reference_no: DF.Data | None
		remarks: DF.SmallText | None
		tax_account: DF.Link | None
		tax_type: DF.Link | None
		to_date: DF.Date | None
	# end: auto-generated types

	# ✅ Custom logic starts here

	def validate(self):
		"""Server-side validation"""
		if not getattr(self, "company", None):
			self.company = frappe.db.get_value("Global Defaults", None, "default_company")
		if not self.company:
			frappe.throw("Company is required.")

		if not self.tax_type:
			frappe.throw("Tax Type is required.")

		if not self.tax_account:
			frappe.throw("Tax Account is required.")

		if not self.mode_of_payment:
			frappe.throw("Mode of Payment is required.")

		if not self.bank_cash_account:
			frappe.throw("Bank or Cash Account is required.")

		if not self.amount or self.amount <= 0:
			frappe.throw("Amount must be greater than zero.")

		if self.from_date and self.to_date and self.from_date > self.to_date:
			frappe.throw("From Date cannot be after To Date.")

		if self.tax_account == self.bank_cash_account:
			frappe.throw("Tax Account and Bank/Cash Account cannot be the same.")

		# ✅ Fiscal year validation
		fiscal_year = frappe.db.get_value(
			"Fiscal Year",
			{
				"year_start_date": ("<=", self.payment_date),
				"year_end_date": (">=", self.payment_date),
			},
			["year_start_date", "year_end_date"],
			as_dict=1,
		)

		if not fiscal_year:
			frappe.throw(f"No Fiscal Year found for date {self.payment_date}")

		payment_date = getdate(self.payment_date)

		if payment_date < fiscal_year.year_start_date or payment_date > fiscal_year.year_end_date:
			frappe.throw(
				f"Payment Date must be within the Fiscal Year "
				f"({fiscal_year.year_start_date} - {fiscal_year.year_end_date})."
			)

	def on_submit(self):
		"""Post GL Entries when submitted"""
		self.make_gl_entries()

	def on_cancel(self):
		"""Reverse and cleanup GL Entries when cancelled"""
		self.make_gl_entries(cancel=1)

		# Remove GL Entries linked to this voucher
		frappe.db.delete("GL Entry", {"voucher_type": "Tax Payment", "voucher_no": self.name})
		frappe.db.commit()


	def make_gl_entries(self, cancel=0):
		"""Create General Ledger Entries"""
		gl_entries = []

		# ✅ Debit Tax Account (reduce liability)
		gl_entries.append(
			self.get_gl_dict(
				{
					"account": self.tax_account,
					"credit": flt(self.amount),
					"credit_in_account_currency": flt(self.amount),
					"against": self.bank_cash_account,
					"remarks": self.remarks or f"Tax Payment {self.name}",
				}
			)
		)

		# ✅ Credit Bank/Cash Account
		gl_entries.append(
			self.get_gl_dict(
				{
					"account": self.bank_cash_account,
					"debit": flt(self.amount),
					"debit_in_account_currency": flt(self.amount),
					"against": self.tax_account,
					"remarks": self.remarks or f"Tax Payment {self.name}",
				}
			)
		)

		make_gl_entries(gl_entries, cancel=cancel, merge_entries=False)

	def get_gl_dict(self, args):
		"""Default values for GL dict"""
		company = self.company or frappe.db.get_value(
			"Global Defaults", None, "default_company"
		)
		if not company:
			frappe.throw("Company not set. Please configure Default Company.")

		gl_dict = {
			"company": company,
			"voucher_type": "Tax Payment",
			"voucher_no": self.name,
			"posting_date": self.payment_date,
		}
		gl_dict.update(args)
		return frappe._dict(gl_dict)


@frappe.whitelist()
def get_payment_mode_account_safe(mode_of_payment=None, company=None):
	if not mode_of_payment:
		frappe.throw("Mode of Payment is required")

	if not company:
		company = frappe.db.get_value("Global Defaults", None, "default_company")
		if not company:
			frappe.throw("Company is required")

	account = frappe.db.get_value(
		"Mode of Payment Account",
		{"parent": mode_of_payment, "company": company},
		"default_account"
	)
	return account
