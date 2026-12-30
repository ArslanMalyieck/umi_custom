import json
import os

import frappe
from frappe.utils import now_datetime

APP_DIR = os.path.dirname(__file__)
DATA_DIR = os.path.join(APP_DIR, "data")
FIXTURES_DIR = os.path.join(APP_DIR, "fixtures")

PACKAGED_REPORTS = [
	"Advanced Cash Flow",
	"Detailed Cash Flow",
	"Merged Transaction Report",
	"Test Report",
	"UMI VAT Summery",
	"VAT Summery report",
	"VAT UMI Summary",
	"aw Material Landed Cost Breakdown",
	"Raw Material Landed Cost Breakdown",
	"BS",
	"Cash And Bank",
	"Income Statement",
	"LCV Stock Ledger",
	"Project Gross Margin",
	"Project Wise Gross Profit",
	"Purchase & Payment Report",
	"Sales & Collections",
	"Villa Test",
]

PACKAGED_DOCTYPES = [
	"Cash Flow Mapper",
	"Cashflow Account Mapping Row",
	"Tax Payment",
	"UMI Stock Import",
	"Invoice Type",
]

STANDARD_REPORT_OVERRIDES = {
	"Stock Ledger": {"add_total_row": 1},
	"Trial Balance": {"prepared_report": 1},
	"General Ledger": {"prepared_report": 1},
	"Asset Depreciation Ledger": {"prepared_report": 1},
}


def _load_json(path):
	with open(path, encoding="utf-8") as f:
		return json.load(f)


def _source_fields():
	try:
		return _load_json(os.path.join(DATA_DIR, "source_fields.json"))
	except Exception:
		return {}


def _move_packaged_docs():
	for dt in PACKAGED_DOCTYPES:
		if frappe.db.exists("DocType", dt):
			frappe.db.set_value("DocType", dt, "module", "UMI Custom", update_modified=False)
	for rpt in PACKAGED_REPORTS:
		if frappe.db.exists("Report", rpt):
			frappe.db.set_value(
				"Report",
				rpt,
				{"module": "UMI Custom", "is_standard": "Yes"},
				update_modified=False,
			)
	frappe.clear_cache()


def _remove_source_docfields():
	for dt, fieldnames in _source_fields().items():
		for fn in fieldnames:
			frappe.db.delete("DocField", {"parent": dt, "fieldname": fn})


def before_install():
	_remove_source_docfields()
	_move_packaged_docs()
	frappe.clear_cache()


def sync_standard_docperms():
	path = os.path.join(DATA_DIR, "standard_docperms.json")
	if not os.path.exists(path):
		return
	rows = _load_json(path)
	pflags = [
		"read", "write", "create", "delete", "submit", "cancel", "amend",
		"report", "export", "print", "email", "share", "select", "if_owner", "import",
	]
	for row in rows:
		parent = row["parent"]
		role = row["role"]
		permlevel = row.get("permlevel") or 0
		existing = frappe.db.sql(
			"select name from `tabDocPerm` where parent=%s and role=%s and permlevel=%s limit 1",
			(parent, role, permlevel),
			as_dict=True,
		)
		values = {flag: int(row.get(flag) or 0) for flag in pflags}
		if existing:
			sets = ", ".join([f"`{flag}`=%({flag})s" for flag in pflags])
			values.update({"name": existing[0]["name"]})
			frappe.db.sql(
				f"update `tabDocPerm` set {sets}, modified=%(modified)s, modified_by=%(modified_by)s where name=%(name)s",
				{**values, "modified": now_datetime(), "modified_by": frappe.session.user},
			)
		else:
			idx = frappe.db.sql(
				"select coalesce(max(idx),0)+1 from `tabDocPerm` where parent=%s", (parent,)
			)[0][0]
			cols = [
				"name", "creation", "modified", "modified_by", "owner", "docstatus",
				"idx", "parent", "parenttype", "parentfield", "role", "permlevel",
			] + pflags
			cols_sql = ", ".join(f"`{c}`" for c in cols)
			ph = ", ".join(f"%({c})s" for c in cols)
			params = {
				"name": frappe.generate_hash(length=10),
				"creation": now_datetime(),
				"modified": now_datetime(),
				"modified_by": frappe.session.user,
				"owner": frappe.session.user,
				"docstatus": 0,
				"idx": idx,
				"parent": parent,
				"parenttype": "DocType",
				"parentfield": "permissions",
				"role": role,
				"permlevel": permlevel,
				**values,
			}
			frappe.db.sql(f"insert into `tabDocPerm` ({cols_sql}) values ({ph})", params)
		frappe.clear_cache(doctype=parent)


def sync_standard_report_overrides():
	for report, values in STANDARD_REPORT_OVERRIDES.items():
		if frappe.db.exists("Report", report):
			frappe.db.set_value("Report", report, values, update_modified=False)


def _apply_snapshot(doctype, name, snap):
	if not snap:
		return
	if doctype == "Dashboard" and name == "Buying" and not frappe.db.exists("Number Card", "undefined of Amend"):
		return
	try:
		if frappe.db.exists(doctype, name):
			doc = frappe.get_doc(doctype, name)
		else:
			doc = frappe.new_doc(doctype)
			doc.name = name
		meta = frappe.get_meta(doctype)
		skip = {
			"name", "owner", "creation", "modified", "modified_by", "docstatus",
			"idx", "doctype", "_comments", "_assign", "_liked_by", "_user_tags",
		}
		for df in meta.fields:
			fn = df.fieldname
			if fn in skip or fn not in snap:
				continue
			if df.fieldtype in ("Table", "Table MultiSelect"):
				continue
			doc.set(fn, snap.get(fn))
		for df in meta.fields:
			if df.fieldtype not in ("Table", "Table MultiSelect"):
				continue
			rows = snap.get(df.fieldname) or []
			doc.set(df.fieldname, [])
			for r in rows:
				child = doc.append(df.fieldname, {})
				for k, v in r.items():
					if k in (
						"name", "parent", "parentfield", "parenttype", "owner",
						"creation", "modified", "modified_by", "docstatus", "idx", "doctype",
					):
						continue
					child.set(k, v)
		doc.flags.ignore_links = True
		doc.flags.ignore_mandatory = True
		doc.flags.ignore_validate = True
		dev_mode = frappe.conf.get("developer_mode")
		try:
			frappe.conf.developer_mode = 0
			doc.save(ignore_permissions=True)
		finally:
			frappe.conf.developer_mode = dev_mode
	except Exception:
		frappe.log_error(title=f"UMI standard override failed: {doctype} {name}")


def sync_standard_workspace_and_dashboard():
	path = os.path.join(DATA_DIR, "standard_overrides.json")
	if not os.path.exists(path):
		return
	overrides = _load_json(path)
	_apply_snapshot("Workspace", "Financial Reports", overrides.get("Financial Reports"))
	_apply_snapshot("Dashboard", "Buying", overrides.get("Buying Dashboard"))


def sync_standard_report_snapshots():
	path = os.path.join(DATA_DIR, "report_snapshots.json")
	if not os.path.exists(path):
		return
	for report, snap in _load_json(path).items():
		_apply_snapshot("Report", report, snap)
		if "letter_head" in snap and frappe.db.exists("Report", report):
			frappe.db.set_value(
				"Report", report, "letter_head", snap.get("letter_head"), update_modified=False
			)


def sync_client_scripts():
	path = os.path.join(FIXTURES_DIR, "client_script.json")
	if not os.path.exists(path):
		return
	for row in _load_json(path):
		name = row.get("name")
		if not name or not frappe.db.exists("Client Script", name):
			continue
		values = {
			"script": row.get("script") or "",
			"enabled": row.get("enabled") or 0,
		}
		if row.get("dt"):
			values["dt"] = row.get("dt")
		if row.get("view"):
			values["view"] = row.get("view")
		frappe.db.set_value("Client Script", name, values, update_modified=False)
	for name in ("custom btn", "Tickets Snchronize"):
		if frappe.db.exists("Client Script", name):
			frappe.db.delete("Client Script", name)


def dedupe_custom_docperms():
	path = os.path.join(FIXTURES_DIR, "custom_docperm.json")
	fixture_names = set()
	if os.path.exists(path):
		fixture_names = {row.get("name") for row in _load_json(path)}
	dups = frappe.db.sql(
		"""select parent, role, permlevel, count(*) c
		from `tabCustom DocPerm`
		group by parent, role, permlevel
		having c > 1""",
		as_dict=True,
	)
	for dup in dups:
		rows = frappe.get_all(
			"Custom DocPerm",
			filters={
				"parent": dup["parent"],
				"role": dup["role"],
				"permlevel": dup["permlevel"],
			},
			fields=["name"],
		)
		if not rows:
			continue
		keep = next((r["name"] for r in rows if r["name"] in fixture_names), rows[0]["name"])
		for row in rows:
			if row["name"] != keep:
				frappe.db.delete("Custom DocPerm", row["name"])


def _apply_all():
	try:
		_move_packaged_docs()
		sync_standard_docperms()
		sync_standard_report_overrides()
		sync_standard_workspace_and_dashboard()
		sync_standard_report_snapshots()
		sync_client_scripts()
		dedupe_custom_docperms()
		from umi_custom.overrides.ksa import apply_ksa_cancel_patch

		apply_ksa_cancel_patch()
	except Exception:
		frappe.log_error(title="UMI custom _apply_all failed")
	frappe.clear_cache()


def after_install():
	_apply_all()


def after_migrate():
	_apply_all()
