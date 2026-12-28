import frappe
from frappe.core.doctype.report.report import Report


class UmiReport(Report):
	def execute_module(self, filters):
		report_override = frappe.get_hooks("report_override", {})
		if report_override.get(self.name):
			method_name = report_override.get(self.name)[0]
			return frappe.get_attr(method_name)(frappe._dict(filters))
		return super().execute_module(filters)
