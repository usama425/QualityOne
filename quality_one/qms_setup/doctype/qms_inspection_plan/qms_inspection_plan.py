# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from quality_one.utils import sampling
from quality_one.utils.calculations import limits_of, validate_limits


class QMSInspectionPlan(Document):
	def validate(self):
		self.clear_stage_fields()
		self.validate_sampling()
		self.validate_characteristics()
		self.validate_unique_active()

	def clear_stage_fields(self):
		if self.stage != "In-Process":
			self.operation = None
		if self.stage != "Incoming":
			self.supplier = None
		if self.stage != "Outgoing":
			self.block_delivery = 0
		if self.stage not in ("Incoming", "Final"):
			self.hold_until_accepted = 0

	def validate_sampling(self):
		if self.sampling_method == "AQL":
			for field in ("aql_major", "aql_minor"):
				if self.get(field):
					try:
						self.set(field, sampling.normalise_aql(self.get(field)))
					except ValueError:
						frappe.throw(_("{0} is not a standard AQL value.").format(self.get(field)))
		elif self.sampling_method == "Fixed Sample" and cint(self.fixed_sample_size) < 1:
			frappe.throw(_("Set how many units to inspect."))
		elif self.sampling_method == "Percentage" and not 0 < flt(self.sample_percent) <= 100:
			frappe.throw(_("The sample percentage must be between 0 and 100."))
		if cint(self.acceptance_number) < 0:
			frappe.throw(_("The acceptance number cannot be negative."))

	def validate_characteristics(self):
		seen = set()
		for row in self.characteristics:
			if row.characteristic in seen:
				frappe.throw(_("Row {0}: {1} is in the plan twice.").format(row.idx, row.characteristic))
			seen.add(row.characteristic)
			if not row.characteristic_type:
				row.characteristic_type = frappe.db.get_value(
					"QMS Inspection Characteristic", row.characteristic, "characteristic_type"
				)
			if row.characteristic_type == "Attribute":
				row.has_lsl = row.has_usl = 0
				row.lsl = row.usl = row.nominal = 0
				row.spc = 0
			else:
				lsl, usl = limits_of(row)
				if lsl is None and usl is None:
					frappe.throw(
						_("Row {0}: give {1} a lower or an upper limit.").format(row.idx, row.characteristic)
					)
				for error in validate_limits(flt(row.nominal), lsl, usl):
					frappe.throw(_("Row {0}: {1}.").format(row.idx, _(error)))
			if row.sampling == "Fixed" and cint(row.sample_size) < 1:
				frappe.throw(_("Row {0}: set the fixed sample size.").format(row.idx))

	def validate_unique_active(self):
		if not self.is_active:
			return
		filters = {
			"item": self.item,
			"stage": self.stage,
			"is_active": 1,
			"name": ["!=", self.name],
			"supplier": self.supplier or ["is", "not set"],
			"operation": self.operation or ["is", "not set"],
		}
		other = frappe.db.get_value("QMS Inspection Plan", filters)
		if other:
			frappe.throw(
				_(
					"Plan {0} is already active for this item and stage. Deactivate it or make this one specific to a supplier or operation."
				).format(other)
			)
