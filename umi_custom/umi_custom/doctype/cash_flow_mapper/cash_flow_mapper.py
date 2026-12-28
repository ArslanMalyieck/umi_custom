# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
import csv
import os
from frappe.model.document import Document

FILE_PATH = os.path.join(frappe.get_site_path("private", "files"), "cashflow_account_mapping_template.csv")

class CashFlowMapper(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.model.document import Document
		from frappe.types import DF

		mappings: DF.Table[Document]
	# end: auto-generated types

	# ---------------- Your Logic ---------------- #

	def load_csv_data(self, replace=False):
		"""Load CSV data into child table"""
		if not replace and self.mappings:
			frappe.msgprint("Data already exists. Use 'Replace Data' instead.")
			return

		if replace:
			self.set("mappings", [])

		if not os.path.exists(FILE_PATH):
			frappe.throw(f"File not found: {FILE_PATH}")

		with open(FILE_PATH, mode="r", encoding="utf-8-sig") as csvfile:
			reader = csv.DictReader(csvfile)

			for row in reader:
				# ✅ Skip completely empty rows
				if not any(v and v.strip() for v in row.values()):
					continue

				# Clean row (convert empty strings to None)
				clean_row = {k: (v if v and v.strip() != "" else None) for k, v in row.items()}
				

				# ✅ Append into child table
				self.append("mappings", {
					"account_name": clean_row.get("Account Name"),
					"account_number": clean_row.get("Account Number"),
					"parent_account": clean_row.get("Parent Account"),
					"root_type": clean_row.get("Root Type"),
					"account_type": clean_row.get("Account Type"),
					"company": clean_row.get("Company"),
					"suggested_section": clean_row.get("Suggested Section"),
				})

		frappe.msgprint("CSV data loaded successfully.")
		

	def export_to_csv(self):
		"""Write current child table back to CSV file (overwrite)"""
		if not self.mappings:
			frappe.throw("No data found in child table to export.")

		# Define mapping: Document field → CSV header
		field_map = {
			"account_name": "Account Name",
			"account_number": "Account Number",
			"parent_account": "Parent Account",
			"root_type": "Root Type",
			"account_type": "Account Type",
			"company": "Company",
			"suggested_section": "Suggested Section",
		}

		# Use CSV headers in this order
		fieldnames = list(field_map.values())

		with open(FILE_PATH, "w", newline="", encoding="utf-8-sig") as csvfile:
			writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
			writer.writeheader()

			for row in self.mappings:
				row_dict = row.as_dict()

				# Convert DocType fieldnames → CSV headers
				csv_row = {csv_field: row_dict.get(doc_field) for doc_field, csv_field in field_map.items()}
				writer.writerow(csv_row)

		frappe.msgprint(f"Data exported to {FILE_PATH} with proper headers.")

# ========== Button Handlers ==========

@frappe.whitelist()
def load_data(docname):
	doc = frappe.get_doc("Cash Flow Mapper", docname)  # <-- Use the doctype name as in UI
	doc.load_csv_data(replace=False)
	doc.save()
	return "Loaded"


@frappe.whitelist()
def replace_data(docname):
	"""Button: Export current child table → CSV"""
	doc = frappe.get_doc("Cash Flow Mapper", docname)  # <-- Use the doctype name as in UI
	doc.export_to_csv()
	return "Exported"
