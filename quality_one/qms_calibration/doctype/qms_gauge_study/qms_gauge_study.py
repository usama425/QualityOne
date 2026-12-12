# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from quality_one.utils import msa

RESULT_FIELDS = (
	"ev",
	"av",
	"grr",
	"pv",
	"tv",
	"pct_ev",
	"pct_av",
	"pct_grr",
	"pct_pv",
	"pct_tolerance",
	"ndc",
	"verdict",
)


class QMSGaugeStudy(Document):
	def validate(self):
		for field in RESULT_FIELDS:
			self.set(field, None if field == "verdict" else 0)
		if not self.readings:
			return
		expected = cint(self.operators) * cint(self.parts) * cint(self.trials)
		if len(self.readings) < expected:
			return
		try:
			result = self.result()
		except ValueError as e:
			frappe.msgprint(_(str(e)), indicator="orange", alert=True)
			return
		for field in RESULT_FIELDS:
			value = result.get(field)
			self.set(field, value if field in ("verdict", "ndc") else flt(value or 0, 6))

	def result(self) -> dict:
		rows = [
			{"operator": r.operator, "part": r.part, "trial": r.trial, "value": r.value}
			for r in self.readings
		]
		return msa.study(rows, self.method, flt(self.tolerance) or None)

	def on_update(self):
		if self.verdict:
			frappe.db.set_value(
				"QMS Gauge",
				self.gauge,
				{"last_grr_pct": self.pct_grr, "last_study": self.name},
				update_modified=False,
			)

	@frappe.whitelist()
	def anova_table(self):
		if self.method != "ANOVA" or not self.verdict:
			return None
		table = self.result().get("table") or {}
		return [{"source": _(k), "df": v[0], "ss": v[1], "ms": v[2]} for k, v in table.items()]

	@frappe.whitelist()
	def make_grid(self):
		"""Rows for every operator, part and trial, ready to type the values in."""
		if self.readings:
			frappe.throw(_("The study already has readings."))
		names = [chr(ord("A") + i) for i in range(cint(self.operators))]
		for trial in range(1, cint(self.trials) + 1):
			for op in names:
				for part in range(1, cint(self.parts) + 1):
					self.append("readings", {"operator": op, "part": part, "trial": trial, "value": 0})
		self.save()
