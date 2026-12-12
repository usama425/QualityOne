# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from quality_one.utils import capa


class QMSCAPA(Document):
	def validate(self):
		for i, why in enumerate(self.whys, start=1):
			why.why_no = i
		if (
			self.status == "Closed"
			and self.get_doc_before_save()
			and self.get_doc_before_save().status != "Closed"
		):
			if self.flags.closing is not True:
				frappe.throw(_("Use Close to close the CAPA."))
		capa.refresh(self)

	def on_update(self):
		capa.sync_actions(self)
		capa.link_back(self)

	@frappe.whitelist()
	def close_capa(self, note: str | None = None):
		from quality_one.utils.roles import require_engineer

		require_engineer()
		self.flags.closing = True
		capa.close(self, note)

	@frappe.whitelist()
	def cancel_capa(self, reason: str):
		from quality_one.utils.roles import require_manager

		require_manager()
		self.status = "Cancelled"
		self.closure_note = reason
		for a in self.actions:
			if a.status == "Open":
				a.status = "Cancelled"
		self.save()

	@frappe.whitelist()
	def reopen(self, reason: str):
		from quality_one.utils.roles import require_manager

		require_manager()
		if self.status not in ("Closed", "Cancelled"):
			frappe.throw(_("The CAPA is not closed."))
		self.status = "Open"
		self.closed_on = None
		self.effectiveness_result = None
		self.save()
		self.add_comment("Comment", _("Reopened: {0}").format(reason))
