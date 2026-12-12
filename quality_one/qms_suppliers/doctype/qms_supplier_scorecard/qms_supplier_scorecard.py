# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from quality_one.utils.calculations import month_start


class QMSSupplierScorecard(Document):
	def validate(self):
		self.period = month_start(frappe.utils.getdate(self.period))
		filters = {"supplier": self.supplier, "period": self.period, "name": ["!=", self.name]}
		if frappe.db.exists("QMS Supplier Scorecard", filters):
			frappe.throw(_("There is already a scorecard for {0} for this month.").format(self.supplier))
