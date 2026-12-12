# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from quality_one.utils import spc_engine
from quality_one.utils.settings import setting_int, today


class QMSSPCChart(Document):
	def validate(self):
		if self.chart_type in ("Xbar-R", "Xbar-S"):
			if cint(self.subgroup_size) < 2:
				frappe.throw(_("Subgroups need at least 2 readings."))
			if self.chart_type == "Xbar-R" and cint(self.subgroup_size) > 25:
				frappe.throw(_("Range charts work for subgroups of up to 25; use Xbar-S."))
		if not cint(self.baseline_subgroups):
			self.baseline_subgroups = setting_int("default_baseline", 25)
		if self.has_lsl and self.has_usl and self.lsl >= self.usl:
			frappe.throw(_("The lower limit must be below the upper limit."))
		if self.is_new():
			self.copy_spec_from_plan()
		if self.limits_frozen and not self.frozen_on:
			self.frozen_on = today()
		elif not self.limits_frozen:
			self.frozen_on = None
		self.flags.new_signals = spc_engine.refresh(self)

	def on_update(self):
		spc_engine.raise_ncrs(self, self.flags.new_signals or [])

	def on_trash(self):
		frappe.db.delete("QMS SPC Signal", {"chart": self.name})
		frappe.db.delete("QMS SPC Subgroup", {"chart": self.name})

	def copy_spec_from_plan(self):
		if self.has_lsl or self.has_usl:
			return
		row = frappe.db.sql(
			"""select c.nominal, c.has_lsl, c.lsl, c.has_usl, c.usl, c.uom
			from `tabQMS Inspection Plan Characteristic` c
			join `tabQMS Inspection Plan` p on p.name = c.parent
			where p.item = %s and c.characteristic = %s and p.is_active = 1
			order by p.modified desc limit 1""",
			(self.item, self.characteristic),
			as_dict=True,
		)
		if row:
			r = row[0]
			self.update(
				{
					"has_lsl": r.has_lsl,
					"lsl": r.lsl,
					"has_usl": r.has_usl,
					"usl": r.usl,
					"target": self.target or r.nominal,
				}
			)
			self.uom = self.uom or r.uom

	@frappe.whitelist()
	def load_history(self):
		from quality_one.utils.roles import require_staff

		require_staff()
		return spc_engine.backfill(self.name)
