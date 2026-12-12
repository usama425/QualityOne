# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime


class QMSQualityHold(Document):
	def validate(self):
		if self.batch_no and frappe.db.get_value("Batch", self.batch_no, "item") != self.item:
			frappe.throw(_("Batch {0} is not a batch of {1}.").format(self.batch_no, self.item))
		if self.is_new():
			self.held_by = self.held_by or frappe.session.user
			self.held_on = self.held_on or now_datetime()

	def on_update(self):
		from quality_one.utils.holds import set_batch_status

		set_batch_status(self.batch_no)

	def on_trash(self):
		if self.status == "Active" and not frappe.flags.in_test and not self.flags.ignore_permissions:
			frappe.throw(_("Release the hold instead of deleting it."))

	@frappe.whitelist()
	def release(self, note: str | None = None):
		from quality_one.utils.roles import require_staff

		require_staff()
		if self.reference_doctype == "QMS Inspection Lot" and self.reason in (
			"Pending Inspection",
			"Rejected Lot",
		):
			lot_status = frappe.db.get_value("QMS Inspection Lot", self.reference_name, "status")
			if lot_status in ("Pending", "In Progress", "Rejected"):
				from quality_one.utils.roles import require_manager

				require_manager()
		self.status = "Released"
		self.released_by = frappe.session.user
		self.released_on = now_datetime()
		self.release_note = note
		self.save()
