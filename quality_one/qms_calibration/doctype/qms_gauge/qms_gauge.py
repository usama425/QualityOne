# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from quality_one.utils import calibration


class QMSGauge(Document):
	def validate(self):
		if cint(self.calibration_interval_days) < 1:
			frappe.throw(_("The calibration interval must be at least one day."))
		if self.range_min and self.range_max and self.range_min >= self.range_max:
			frappe.throw(_("The range start must be below its end."))
		calibration.reference_points(self.reference_points)
		self.calibration_status = calibration.gauge_status(self)
