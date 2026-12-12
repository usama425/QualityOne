# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class QMSDefectCode(Document):
	def validate(self):
		self.code = (self.code or "").strip().upper()
