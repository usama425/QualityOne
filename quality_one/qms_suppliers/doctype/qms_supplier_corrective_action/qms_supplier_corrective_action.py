# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe.utils import add_days

from quality_one.utils import suppliers
from quality_one.utils.settings import setting_int, today


class QMSSupplierCorrectiveAction(Document):
	def validate(self):
		if not self.response_due:
			self.response_due = add_days(today(), setting_int("scar_response_days", 14))
		if not self.contact_email and self.supplier:
			self.contact_email = suppliers.supplier_email(self.supplier)

	def on_update(self):
		if self.nonconformance and frappe.db.exists("QMS Nonconformance", self.nonconformance):
			if not frappe.db.get_value("QMS Nonconformance", self.nonconformance, "scar"):
				frappe.db.set_value(
					"QMS Nonconformance", self.nonconformance, "scar", self.name, update_modified=False
				)

	@frappe.whitelist()
	def send(self):
		from quality_one.utils.roles import require_engineer

		require_engineer()
		suppliers.send_scar(self)

	@frappe.whitelist()
	def review(self, accept: int, comment: str | None = None):
		from quality_one.utils.roles import require_engineer

		require_engineer()
		suppliers.review(self, bool(int(accept)), comment)

	@frappe.whitelist()
	def close_scar(self):
		from quality_one.utils.roles import require_engineer

		require_engineer()
		suppliers.close_scar(self)

	@frappe.whitelist()
	def cancel_scar(self, reason: str):
		from quality_one.utils.roles import require_manager

		require_manager()
		self.status = "Cancelled"
		self.token_hash = None
		self.review_comment = reason
		self.save()
