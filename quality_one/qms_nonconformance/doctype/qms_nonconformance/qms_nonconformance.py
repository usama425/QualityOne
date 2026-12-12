# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from quality_one.utils import nonconformance
from quality_one.utils.calculations import check_dispositions


class QMSNonconformance(Document):
	def validate(self):
		if not self.owner_user:
			self.owner_user = frappe.session.user
		if not self.company:
			from quality_one.utils.settings import setting

			self.company = setting("company") or frappe.defaults.get_global_default("company")
		for error in check_dispositions(self.qty_nonconforming, [r.as_dict() for r in self.dispositions]):
			frappe.throw(_(error))
		before = self.get_doc_before_save()
		old_rows = {r.name: r for r in before.dispositions} if before else {}
		for row in self.dispositions:
			old = old_rows.get(row.name)
			if old and old.status != "Planned" and (old.qty != row.qty or old.disposition != row.disposition):
				frappe.throw(_("Row {0}: a disposition that has started cannot be changed.").format(row.idx))
		if self.status == "Open" and self.dispositions:
			self.status = "Under Review"
		if self.status == "Disposition Approved" and before and self.mrb_required:
			plan = [(r.disposition, r.qty) for r in self.dispositions if r.status != "Cancelled"]
			if plan != [(r.disposition, r.qty) for r in before.dispositions if r.status != "Cancelled"]:
				# a changed plan needs a new approval
				self.status = "Under Review"
				self.mrb_approved_by = self.mrb_approved_on = None
		nonconformance.compute(self)

	def after_insert(self):
		nonconformance.after_insert(self)

	def on_trash(self):
		if self.status not in ("Open", "Cancelled"):
			frappe.throw(_("Cancel the nonconformance instead of deleting it."))

	@frappe.whitelist()
	def approve_dispositions(self, comment: str | None = None):
		nonconformance.approve(self, comment)

	@frappe.whitelist()
	def execute_disposition(self, row: str):
		from quality_one.utils.roles import require_staff

		require_staff()
		return nonconformance.execute(self, row)

	@frappe.whitelist()
	def close_ncr(self, note: str | None = None):
		from quality_one.utils.roles import require_engineer

		require_engineer()
		nonconformance.close(self, note)

	@frappe.whitelist()
	def cancel_ncr(self, reason: str):
		from quality_one.utils.roles import require_manager

		require_manager()
		if self.status == "Closed":
			frappe.throw(_("A closed nonconformance cannot be cancelled."))
		if any(
			r.status in ("In Progress", "Done") and r.disposition != "Use As Is" for r in self.dispositions
		):
			frappe.throw(_("Some dispositions have already moved stock; cancel those documents first."))
		self.status = "Cancelled"
		self.closure_note = reason
		self.save()

	@frappe.whitelist()
	def make_capa(self):
		from quality_one.utils.capa import create_capa

		if self.capa:
			return self.capa
		name = create_capa(
			title=self.title or self.name,
			source="Nonconformance",
			nonconformance=self.name,
			customer_complaint=self.customer_complaint,
			item=self.item,
			supplier=self.supplier,
			customer=self.customer,
			defect_code=self.defects[0].defect_code if self.defects else None,
			problem=frappe.utils.strip_html(self.description or ""),
			priority="High" if self.severity == "Critical" else "Medium",
		)
		self.db_set("capa", name)
		return name

	@frappe.whitelist()
	def make_scar(self):
		from quality_one.utils.suppliers import create_scar

		if not self.supplier:
			frappe.throw(_("Set the supplier first."))
		if self.scar:
			return self.scar
		name = create_scar(self)
		self.db_set("scar", name)
		return name
