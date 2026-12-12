# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from quality_one.utils.calculations import fmea_priority, rpn
from quality_one.utils.settings import setting_int


class QMSFMEA(Document):
	def validate(self):
		rpn_limit = setting_int("fmea_rpn_threshold", 100)
		severity_limit = setting_int("fmea_severity_threshold", 9)
		for row in self.rows:
			try:
				row.rpn = rpn(row.severity, row.occurrence, row.detection)
				row.new_rpn = rpn(row.new_severity, row.new_occurrence, row.new_detection)
			except ValueError as e:
				frappe.throw(_("Row {0}: {1}.").format(row.idx, _(str(e))))
			row.priority = fmea_priority(
				row.severity, row.occurrence, row.detection, rpn_limit, severity_limit
			)
			if row.priority == "High" and not row.recommended_action:
				frappe.msgprint(
					_("Row {0} ({1}) is high priority and has no recommended action.").format(
						row.idx, row.failure_mode
					),
					alert=True,
					indicator="orange",
				)
		self.max_rpn = max([r.rpn for r in self.rows] or [0])
		self.high_risk_rows = sum(1 for r in self.rows if r.priority == "High")
		self.open_actions = sum(1 for r in self.rows if r.recommended_action and not r.action_taken)
