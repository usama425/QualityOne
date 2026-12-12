# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, getdate

from quality_one.utils.settings import setting, setting_int, today


class QMSCustomerComplaint(Document):
	def validate(self):
		self.response_due = add_days(
			getdate(self.received_on or today()), setting_int("complaint_response_days", 5)
		)
		if not self.company:
			self.company = setting("company") or frappe.defaults.get_global_default("company")
		if not self.contact_email and self.customer:
			self.contact_email = frappe.db.get_value("Customer", self.customer, "email_id")
		if self.delivery_note and not self.item:
			items = frappe.get_all(
				"Delivery Note Item", filters={"parent": self.delivery_note}, pluck="item_code"
			)
			if len(set(items)) == 1:
				self.item = items[0]

	@frappe.whitelist()
	def start_investigation(self):
		from quality_one.utils.holds import create_hold
		from quality_one.utils.nonconformance import create_from_complaint
		from quality_one.utils.roles import require_staff

		require_staff()
		if not self.nonconformance:
			self.nonconformance = create_from_complaint(self)
		if self.batch_no and self.item and not self.quality_hold:
			self.quality_hold = create_hold(
				self.item,
				self.batch_no,
				None,
				"Customer Complaint",
				self.qty_affected,
				self.doctype,
				self.name,
			)
		if self.status == "Open":
			self.status = "Investigating"
		self.save()
		return self.nonconformance

	@frappe.whitelist()
	def make_capa(self):
		from quality_one.utils.capa import create_capa

		if self.capa:
			return self.capa
		name = create_capa(
			title=_("Complaint {0}: {1}").format(self.name, self.item_name or self.category),
			source="Customer Complaint",
			customer_complaint=self.name,
			nonconformance=self.nonconformance,
			item=self.item,
			customer=self.customer,
			problem=frappe.utils.strip_html(self.description or ""),
			priority="High" if self.severity == "Critical" else "Medium",
		)
		self.db_set("capa", name)
		if self.nonconformance:
			frappe.db.set_value("QMS Nonconformance", self.nonconformance, "capa", name)
		return name

	@frappe.whitelist()
	def make_credit_note(self):
		from quality_one.utils.erpnext import make_credit_note
		from quality_one.utils.roles import require_manager

		require_manager()
		if not self.sales_invoice:
			frappe.throw(_("Set the sales invoice first."))
		if self.credit_note:
			return self.credit_note
		note = make_credit_note(self.sales_invoice, self.item, self.qty_affected, self.name)
		self.db_set({"credit_note": note.name, "resolution": "Credit Note"})
		return note.name

	@frappe.whitelist()
	def send_response(self):
		from quality_one.utils.notify import complaint_response
		from quality_one.utils.roles import require_staff

		require_staff()
		if not self.response:
			frappe.throw(_("Write the response to the customer first."))
		if not self.contact_email:
			frappe.throw(_("Set the contact email first."))
		complaint_response(self)
		self.status = "Responded"
		self.responded_on = today()
		self.save()

	@frappe.whitelist()
	def close_complaint(self, satisfied: str | None = None):
		from quality_one.utils.holds import release_hold
		from quality_one.utils.roles import require_engineer

		require_engineer()
		self.status = "Closed"
		self.closed_on = today()
		if satisfied:
			self.customer_satisfied = satisfied
		self.save()
		release_hold(self.quality_hold, _("Complaint {0} closed").format(self.name))

	@frappe.whitelist()
	def reject_complaint(self, reason: str):
		from quality_one.utils.holds import release_hold
		from quality_one.utils.roles import require_engineer

		require_engineer()
		self.status = "Rejected"
		self.resolution = "Rejected"
		self.closed_on = today()
		self.response = self.response or reason
		self.save()
		self.add_comment("Comment", _("Rejected: {0}").format(reason))
		release_hold(self.quality_hold, _("Complaint {0} rejected").format(self.name))
