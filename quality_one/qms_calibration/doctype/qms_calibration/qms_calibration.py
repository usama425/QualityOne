# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from quality_one.utils import calibration


class QMSCalibration(Document):
	def validate(self):
		if not self.performed_by and self.provider == "Internal":
			self.performed_by = frappe.session.user
		calibration.evaluate(self)

	def before_submit(self):
		if not self.points:
			frappe.throw(_("Enter the readings first."))
		calibration.assess_impact(self)

	def on_submit(self):
		calibration.update_gauge(self)
		if self.as_found_result == "Fail" and self.impacts:
			from quality_one.utils.notify import alert, managers

			alert(
				managers(),
				_("Gauge {0} was out of tolerance: {1} inspection(s) to review").format(
					self.gauge, len(self.impacts)
				),
				self.doctype,
				self.name,
			)

	def on_cancel(self):
		calibration.update_gauge(self, cancelled=True)

	@frappe.whitelist()
	def raise_impact_ncr(self):
		from quality_one.utils.roles import require_engineer

		require_engineer()
		return calibration.raise_impact_ncr(self)
