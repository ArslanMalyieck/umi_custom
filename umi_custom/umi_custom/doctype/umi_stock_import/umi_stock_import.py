# Copyright (c) 2025, BOT Solutions
# UMI Stock Import with Landed Cost Integration (Stable Version)

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, nowdate
import pandas as pd
import os, traceback

SUPPLIER_NAME = "Creditors"  # Supplier fixed as per business logic


class UMIStockImport(Document):
	pass


@frappe.whitelist()
def import_from_file(docname):
	doc = frappe.get_doc("UMI Stock Import", docname)
	file_url = doc.file
	log_messages = []

	def log(msg, level="info"):
		msg_text = f"[{level.upper()}] {msg}"
		log_messages.append(msg_text)
		frappe.msgprint(msg_text)

	def to_float(val):
		try:
			return flt(str(val).replace(",", "")) if val not in (None, "") else 0.0
		except Exception:
			return 0.0

	def find_account_for_label(label, company):
		if not label:
			return None
		acc = frappe.db.get_value("Account", {"name": label, "company": company}, "name")
		if acc:
			return acc
		try:
			parts = label.split("-")
			if len(parts) >= 2:
				fragment = parts[1].strip()
				acc = frappe.db.get_value(
					"Account",
					{"company": company, "account_name": ["like", f"%{fragment}%"]},
					"name",
				)
				if acc:
					return acc
		except Exception:
			pass
		acc = frappe.db.get_value(
			"Account",
			{"company": company, "name": ["like", f"%{label}%"]},
			"name",
		)
		return acc

	try:
		log("🚀 Starting UMI Stock Import process...")

		if not file_url:
			frappe.throw(_("Please attach an Excel file."))

		from frappe.utils.file_manager import get_file_path
		file_path = get_file_path(file_url)
		if not os.path.exists(file_path):
			frappe.throw(_("File not found: {0}").format(file_path))

		df = pd.read_excel(file_path, dtype=str).fillna("")
		df.columns = [c.strip().lower() for c in df.columns]

		column_map = {
			"description": "item_code",
			"item name":"item_name",
			"item": "item_code",
			"code": "item_code",
			"stock in pcs": "quantity",
			"stock in pcs.": "quantity",
			"qty": "quantity",
			"weightage/pcs":"weight",
			"stock qty": "quantity",
			"average cost per pc": "rate",
			"avg cost per pc": "rate",
			"average cost": "rate",
			"unit rate": "rate",
			"cost": "rate",
		}
		for old, new in column_map.items():
			for col in df.columns:
				if col == old:
					df.rename(columns={col: new}, inplace=True)

		required_cols = ["item_code", "quantity"]
		missing = [c for c in required_cols if c not in df.columns]
		if missing:
			log(f"❌ Missing required columns: {missing}", "error")
			frappe.throw(_("Missing required columns: {0}").format(", ".join(missing)))

		LANDED_COST_COLS = [
			"510104 - COGS- Local Transportation - UMI",
			"510106 - Slitting - UMI",
			"510107 - Port fees - UMI",
			"510110 - Unloading fees - UMI",
			"510401 - Custom Duty Paid - UMI",
			"510402 - Custom Clearance - UMI",
			"5107 - SABER - UMI",
			"5227 - Agent, Port and Unloading Fees - UMI",
		]

		results = {"created_items": 0, "processed_rows": 0, "skipped_lcv": 0, "errors": []}

		for idx, row in df.iterrows():
			row_no = idx + 1
			try:
				item_code = str(row.get("item_code") or "").strip()
				item_name = str(row.get("item_name") or "").strip()
				qty = to_float(row.get("quantity"))
				rate = to_float(row.get("rate"))
				weight = to_float(row.get("weight"))

				log(f"➡️ Row {row_no}: Item '{item_code}', Qty {qty}, Rate {rate}")

				if not item_code:
					log(f"❌ Row {row_no}: Missing Item Code — skipped", "error")
					results["errors"].append(f"Row {row_no}: Missing Item Code")
					continue
				if qty <= 0:
					log(f"⚠️ Row {row_no}: Invalid Quantity ({qty}) — skipped", "warn")
					results["errors"].append(f"Row {row_no}: Invalid Quantity ({qty})")
					continue

				if not frappe.db.exists("Item", item_code):
					log(f"🆕 Creating Item: {item_code}")
					item_data = {
						"doctype": "Item",
						"item_code": item_code,
						"item_name": item_name,
						"description": item_code,
						"is_stock_item": 1,
						"item_group": "Raw Material",
						"stock_uom": doc.default_uom or "PCS",
						"purchase_uom": doc.default_uom or "PCS",
					}
					if weight > 0:
						item_data.update({
							"weight_per_unit": weight,
							"weight_uom": "kg"
						})

					item_doc = frappe.get_doc(item_data)
					item_doc.insert(ignore_permissions=True)
					results["created_items"] += 1
				else:
					log(f"✅ Item exists: {item_code}")
					if weight > 0:
						frappe.db.set_value("Item", item_code, {
							"weight_per_unit": weight,
							"weight_uom": "kg"
						})

				pr = frappe.get_doc({
					"doctype": "Purchase Receipt",
					"supplier": SUPPLIER_NAME,
					"company": doc.company,
					"posting_date": doc.posting_date or nowdate(),
					"set_posting_time": 1,
					"items": [{
						"item_code": item_code,
						"qty": qty,
						"rate": rate,
						"warehouse": doc.warehouse,
					}]
				})
				pr.insert(ignore_permissions=True)
				pr.submit()
				log(f"📦 Purchase Receipt created: {pr.name}")

				lcv = frappe.new_doc("Landed Cost Voucher")
				lcv.company = doc.company
				lcv.posting_date = doc.posting_date or nowdate()
				lcv.distribute_charges_based_on = "Amount"

				# Attach PR manually
				lcv.append("purchase_receipts", {
					"receipt_document_type": "Purchase Receipt",
					"receipt_document": pr.name,
					"posting_date":pr.posting_date,
					"supplier":SUPPLIER_NAME,
					"grand_total":pr.grand_total,

				})

				# ✅ Manually fetch items from PR instead of using get_items_from_purchase_receipts()
				for pr_item in frappe.get_all(
					"Purchase Receipt Item",
					filters={"parent": pr.name},
					fields=["name", "item_code", "description", "qty", "rate", "amount"]
				):
					lcv.append("items", {
						"item_code": pr_item.item_code,
						"description": pr_item.description,
						"qty": pr_item.qty,
						"rate": pr_item.rate,
						"amount": pr_item.amount,
						"receipt_document_type": "Purchase Receipt",
						"receipt_document": pr.name,
						"purchase_receipt_item": pr_item.name,  # ✅ This link is crucial
						"cost_center": "Main - UMI"
					})

				# Build LCV charges
				lcv_charges = []
				missing_columns = []
				total_charges = 0.0
				for wanted_label in LANDED_COST_COLS:
					wanted_lower = wanted_label.lower()
					match_col = next((c for c in df.columns if wanted_lower in c), None)
					if not match_col:
						missing_columns.append(wanted_label)
						continue

					amt = to_float(row.get(match_col))
					if amt <= 0:
						continue

					account_name = find_account_for_label(wanted_label, doc.company)
					if not account_name:
						log(f"⚠️ Row {row_no}: Account not found for '{wanted_label}' — skipping this charge", "warn")
						continue

					ch = {
						"description": wanted_label,
						"expense_account": account_name,
						"amount": amt,
					}
					lcv.append("taxes", ch)
					total_charges += amt
					lcv_charges.append(ch)

				if not lcv_charges:
					results["skipped_lcv"] += 1
					if missing_columns:
						log(f"⚠️ Row {row_no}: LCV skipped — missing landed cost columns: {', '.join(missing_columns)}", "warn")
					else:
						log(f"⚠️ Row {row_no}: LCV skipped — no positive landed cost values found", "warn")
					frappe.db.commit()
					results["processed_rows"] += 1
					continue

				lcv.total_taxes_and_charges = total_charges
				lcv.save(ignore_permissions=True)
				# from erpnext.stock.doctype.landed_cost_voucher.landed_cost_voucher import update_landed_cost_in_stock_ledger

				try:
					lcv.submit()
					# update_landed_cost_in_stock_ledger(lcv.name)
					log(f"💰 Landed Cost Voucher created: {lcv.name} | Total Charges: {total_charges}")
				except Exception as e_submit:
					log(f"❌ Failed to submit LCV for PR {pr.name}: {str(e_submit)}", "error")
					frappe.log_error(traceback.format_exc(), "LCV Submission Error")
					results["errors"].append(f"Row {row_no}: LCV submit failed: {str(e_submit)}")
					frappe.db.rollback()
					continue

				frappe.db.commit()
				results["processed_rows"] += 1
				log(f"✅ Row {row_no}: Successfully imported {item_code}")

			except Exception as e_row:
				tb = traceback.format_exc()
				reason = str(e_row)
				if "NoneType" in reason:
					reason = "Possibly due to missing Purchase Receipt items or incorrect LCV fetch logic."
				log(f"❌ Row {row_no} failed: {reason}", "error")
				frappe.log_error(tb, f"UMI Stock Import Row {row_no} Error")
				frappe.db.rollback()
				continue

		summary = (
			f"<b>Import Completed</b><br>"
			f"Processed Rows: {results['processed_rows']}<br>"
			f"New Items Created: {results['created_items']}<br>"
			f"LCVs Skipped: {results['skipped_lcv']}<br>"
			f"Errors: {len(results['errors'])}"
		)
		log(summary)
		frappe.msgprint(_(summary))

	except Exception as e:
		frappe.log_error(traceback.format_exc(), "UMI Stock Import Critical Error")
		frappe.throw(f"Critical Error: {e}")

	finally:
		log_file = frappe.get_site_path("logs", f"umi_stock_import_{nowdate()}.log")
		with open(log_file, "w", encoding="utf-8") as f:
			f.write("\n".join(log_messages))
		log(f"📘 Full log saved to: {log_file}")

	return results
