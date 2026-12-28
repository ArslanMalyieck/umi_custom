import html
import os

import frappe
from frappe import _

from ksa_compliance import logger
from ksa_compliance import zatca_cli as cli
from ksa_compliance.ksa_compliance.doctype.sales_invoice_additional_fields.sales_invoice_additional_fields import (
	SalesInvoiceAdditionalFields,
)
from ksa_compliance.ksa_compliance.doctype.zatca_business_settings.zatca_business_settings import (
	ZATCABusinessSettings,
)
from ksa_compliance.invoice import InvoiceType
from ksa_compliance.output_models.e_invoice_output_model import Einvoice
from ksa_compliance.translation import ft
from ksa_compliance.zatca_cli import check_pdfa3b_support_or_throw


def generate_umi_xml_file(data: dict):
	env = frappe.get_jenv()
	lstrip = env.lstrip_blocks
	trim = env.trim_blocks
	env.lstrip_blocks = True
	env.trim_blocks = True
	try:
		try:
			template = env.get_template("umi_custom/templates/ksa_e_invoice.xml")
		except Exception:
			template_path = frappe.get_app_path("umi_custom", "templates", "ksa_e_invoice.xml")
			template = env.from_string(open(template_path, encoding="utf-8").read())
		return template.render(
			{
				"invoice": data.get("invoice"),
				"seller_details": data.get("seller_details"),
				"buyer_details": data.get("buyer_details"),
				"business_settings": data.get("business_settings"),
				"prepayment_invoice": data.get("prepayment_invoice"),
			}
		)
	finally:
		env.lstrip_blocks = lstrip
		env.trim_blocks = trim


class UmiSalesInvoiceAdditionalFields(SalesInvoiceAdditionalFields):
	def _prepare_for_zatca(self, settings: ZATCABusinessSettings, invoice_type: InvoiceType):
		counting_settings_id, pre_invoice_counter, pre_invoice_hash = frappe.db.get_values(
			"ZATCA Invoice Counting Settings",
			{"business_settings_reference": settings.name},
			["name", "invoice_counter", "previous_invoice_hash"],
			for_update=True,
		)[0]

		self.invoice_counter = pre_invoice_counter + 1
		self.previous_invoice_hash = pre_invoice_hash

		einvoice = Einvoice(sales_invoice_additional_fields_doc=self, invoice_type=invoice_type)

		cert_path = settings.compliance_cert_path if self.is_compliance_mode else settings.cert_path
		invoice_xml = generate_umi_xml_file(einvoice.result)
		result = cli.sign_invoice(
			settings.zatca_cli_path, settings.java_home, invoice_xml, cert_path, settings.private_key_path
		)

		if settings.validate_generated_xml and not self.is_compliance_mode:
			validation_result = cli.validate_invoice(
				settings.zatca_cli_path,
				settings.java_home,
				result.signed_invoice_path,
				settings.cert_path,
				self.previous_invoice_hash,
			)
			self.validation_messages = "\n".join(validation_result.messages)
			self.validation_errors = "\n".join(validation_result.errors_and_warnings)
			if validation_result.details:
				logger.info(f"Validation Errors: {validation_result.details.errors}")
				logger.info(f"Validation Warnings: {validation_result.details.warnings}")

				is_invalid = (
					(not validation_result.details.is_valid)
					or validation_result.details.errors
					or validation_result.details.warnings
				)
				if settings.block_invoice_on_invalid_xml and is_invalid:
					html_message = ""
					text_message = ""
					if validation_result.details.errors:
						text_message += ft("Errors") + "\n"
						html_message += f"<h4>{ft('Errors')}</h4>"
						html_message += "<ul>"
						for code, error in validation_result.details.errors.items():
							html_message += f"<li><b>{html.escape(code)}</b>: {html.escape(error)}</li>"
							text_message += f"{code}: {error}\n"
						html_message += "</ul>"

					if validation_result.details.warnings:
						text_message += ft("Warnings") + "\n"
						html_message += f"<h4>{ft('Warnings')}</h4>"
						html_message += "<ul>"
						for code, warning in validation_result.details.warnings.items():
							html_message += f"<li><b>{html.escape(code)}</b>: {html.escape(warning)}</li>"
							text_message += f"{code}: {warning}\n"
						html_message += "</ul>"

					frappe.log_error(
						title=ft("ZATCA Validation Error"),
						message=text_message + "\n\n" + invoice_xml,
						reference_doctype=self.invoice_doctype,
						reference_name=self.sales_invoice,
					)
					frappe.throw(title=ft("ZATCA Validation Error"), msg=html_message)

		self.invoice_hash = result.invoice_hash
		self.qr_code = result.qr_code
		self.invoice_xml = result.signed_invoice_xml

		logger.info(
			f"Changing invoice counter, hash from: {pre_invoice_counter}, {pre_invoice_hash} -> "
			f"{self.invoice_counter}, {self.invoice_hash}"
		)
		frappe.db.set_value(
			"ZATCA Invoice Counting Settings",
			counting_settings_id,
			{"invoice_counter": self.invoice_counter, "previous_invoice_hash": self.invoice_hash},
		)

	def before_cancel(self) -> None:
		frappe.msgprint(
			msg=_("You cannot cancel sales invoice according to ZATCA Regulations."),
			title=_("This Action Is Not Allowed"),
		)


def apply_ksa_cancel_patch():
	import ksa_compliance.standard_doctypes.sales_invoice as ksa_si

	if getattr(ksa_si, "_umi_cancel_patched", False):
		return

	def prevent_cancellation_of_sales_invoice(self, method=None):
		if ksa_si.ZATCABusinessSettings.is_enabled_for_company(self.company):
			frappe.msgprint(
				msg=_("You cannot cancel sales invoice according to ZATCA Regulations."),
				title=_("This Action Is Not Allowed"),
			)

	ksa_si.prevent_cancellation_of_sales_invoice = prevent_cancellation_of_sales_invoice
	ksa_si._umi_cancel_patched = True
