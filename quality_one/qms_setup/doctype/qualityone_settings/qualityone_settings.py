# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint


class QualityOneSettings(Document):
	def validate(self):
		for field in (
			"repeat_window_days",
			"effectiveness_days",
			"complaint_response_days",
			"scar_response_days",
		):
			if cint(self.get(field)) < 0:
				frappe.throw(_("{0} cannot be negative.").format(_(self.meta.get_label(field))))
		if self.company:
			for field in ("rejected_warehouse", "scrap_warehouse", "rework_warehouse"):
				warehouse = self.get(field)
				if warehouse and frappe.db.get_value("Warehouse", warehouse, "company") != self.company:
					frappe.throw(_("{0} belongs to another company.").format(warehouse))

	def on_update(self):
		from quality_one.utils.settings import clear_cache

		clear_cache()
