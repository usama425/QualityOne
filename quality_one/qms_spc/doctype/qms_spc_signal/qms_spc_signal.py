# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime


class QMSSPCSignal(Document):
	def validate(self):
		if self.status == "Closed" and self.has_value_changed("status"):
			if not (self.action_taken or self.assignable_cause):
				frappe.throw(_("Record the assignable cause or the action taken before closing the signal."))
			self.closed_by = frappe.session.user
			self.closed_on = now_datetime()
		elif self.status != "Closed":
			self.closed_by = self.closed_on = None

	def on_update(self):
		count = frappe.db.count("QMS SPC Signal", {"chart": self.chart, "status": ["!=", "Closed"]})
		frappe.db.set_value("QMS SPC Chart", self.chart, "open_signals", count, update_modified=False)
