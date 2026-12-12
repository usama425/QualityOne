# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from quality_one.utils import inspection


class QMSInspectionLot(Document):
	def before_insert(self):
		inspection.apply_plan(self)

	def validate(self):
		if flt(self.lot_qty) <= 0:
			frappe.throw(_("The lot size must be positive."))
		if not self.is_new() and self.docstatus == 0 and self.has_value_changed("inspection_plan"):
			if self.readings:
				frappe.throw(_("Clear the readings before changing the plan."))
			inspection.apply_plan(self)
		if not self.uom:
			self.uom = frappe.get_cached_value("Item", self.item, "stock_uom")
		inspection.check_gauges(self)
		inspection.evaluate(self)

	def after_insert(self):
		inspection.hold_on_insert(self)

	def before_submit(self):
		if not self.decision:
			frappe.throw(
				_(
					"The lot cannot be decided yet: {0}. A lot can be rejected early, but acceptance needs every reading."
				).format(self.decision_reason),
				title=_("Readings Missing"),
			)
		if not self.inspector:
			self.inspector = frappe.session.user
		if not self.inspection_date:
			from quality_one.utils.settings import today

			self.inspection_date = today()

	def on_submit(self):
		inspection.on_submit(self)

	def on_cancel(self):
		inspection.on_cancel(self)

	def on_trash(self):
		if self.quality_hold and frappe.db.exists("QMS Quality Hold", self.quality_hold):
			frappe.db.set_value("QMS Inspection Lot", self.name, "quality_hold", None)
			frappe.delete_doc("QMS Quality Hold", self.quality_hold, ignore_permissions=True, force=True)
		from quality_one.utils.holds import set_batch_status

		set_batch_status(self.batch_no)
