# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

from quality_one.utils.settings import today


class QMSApprovedSupplier(Document):
	def validate(self):
		filters = {
			"supplier": self.supplier,
			"item": self.item or ["is", "not set"],
			"name": ["!=", self.name],
		}
		if frappe.db.exists("QMS Approved Supplier", filters):
			frappe.throw(
				_("{0} already has an entry for this item on the approved supplier list.").format(
					self.supplier
				)
			)
		if self.valid_until and self.approved_on and getdate(self.valid_until) < getdate(self.approved_on):
			frappe.throw(_("Valid Until is before the approval date."))
		if self.has_value_changed("status") and self.status == "Approved":
			self.approved_by = frappe.session.user
			self.approved_on = self.approved_on or today()
