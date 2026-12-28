# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

# import frappe
from frappe.model.document import Document


class CashflowAccountMappingRow(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		account_name: DF.Data | None
		account_number: DF.Data | None
		account_type: DF.Data | None
		company: DF.Data | None
		parent: DF.Data
		parent_account: DF.Data | None
		parentfield: DF.Data
		parenttype: DF.Data
		root_type: DF.Data | None
		suggested_section: DF.Data | None
	# end: auto-generated types
	pass
