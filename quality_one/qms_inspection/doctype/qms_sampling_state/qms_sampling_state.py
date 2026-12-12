# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class QMSSamplingState(Document):
	def validate(self):
		filters = {
			"inspection_plan": self.inspection_plan,
			"item": self.item,
			"supplier": self.supplier or ["is", "not set"],
			"name": ["!=", self.name],
		}
		if frappe.db.exists("QMS Sampling State", filters):
			frappe.throw(_("There is already a switching state for this plan, item and supplier."))

	@frappe.whitelist()
	def resume_after_corrective_action(self, note: str | None = None):
		"""ISO 2859-1 9.4: inspection restarts on tightened once the supplier's corrective action is accepted."""
		from quality_one.utils import sampling
		from quality_one.utils.roles import require_manager
		from quality_one.utils.settings import today

		require_manager()
		if self.severity != "Discontinued":
			frappe.throw(_("Inspection is not discontinued."))
		state = sampling.resume({"severity": self.severity})
		self.severity = state["severity"]
		self.consecutive_accepted = self.switching_score = self.rejected_on_tightened = 0
		self.last_change = today()
		self.log = ((self.log or "") + f"\n{today()}: resumed on tightened inspection. {note or ''}").strip()
		self.save()
