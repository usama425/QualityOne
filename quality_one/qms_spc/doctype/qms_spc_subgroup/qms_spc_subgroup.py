# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from quality_one.utils import spc
from quality_one.utils.spc_engine import parse_readings, recompute


class QMSSPCSubgroup(Document):
	def validate(self):
		chart_type = frappe.db.get_value("QMS SPC Chart", self.chart, "chart_type")
		self.chart_type = chart_type
		if chart_type == "p":
			if cint(self.inspected) < 1:
				frappe.throw(_("Enter how many units were inspected."))
			if cint(self.defectives) > cint(self.inspected) or cint(self.defectives) < 0:
				frappe.throw(_("Defective units must be between 0 and the units inspected."))
			self.fraction_defective = cint(self.defectives) / cint(self.inspected)
			self.n = cint(self.inspected)
			self.mean = self.range_value = self.std_dev = 0
			return
		values = parse_readings(self.readings)
		if chart_type == "I-MR" and len(values) != 1:
			frappe.throw(_("An individuals chart takes one value per subgroup."))
		if chart_type in ("Xbar-R", "Xbar-S") and len(values) < 2:
			frappe.throw(_("A subgroup needs at least 2 readings."))
		stats = spc.subgroup_stats(values)
		self.n = stats["n"]
		self.mean = stats["mean"]
		self.range_value = stats["range"]
		self.std_dev = stats["std_dev"]

	def on_update(self):
		if not self.flags.skip_recompute:
			recompute(self.chart)

	def on_trash(self):
		frappe.db.delete("QMS SPC Signal", {"subgroup": self.name})

	def after_delete(self):
		if not self.flags.skip_recompute and frappe.db.exists("QMS SPC Chart", self.chart):
			recompute(self.chart)
