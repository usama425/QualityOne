# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt

from quality_one.utils.calculations import supplier_score
from quality_one.utils.reports import col, date_range
from quality_one.utils.settings import setting_float
from quality_one.utils.suppliers import month_figures, suppliers_active


def execute(filters=None):
	filters = frappe._dict(filters or {})
	start, end = date_range(filters)
	names = [filters.supplier] if filters.get("supplier") else suppliers_active(start, end)
	received = frappe.db.sql(
		"""select distinct p.supplier from `tabPurchase Receipt` p
		where p.docstatus = 1 and p.is_return = 0 and p.posting_date >= %s and p.posting_date < %s""",
		(start, end),
		pluck=True,
	)
	if not filters.get("supplier"):
		names = sorted(set(names) | set(received))
	target = setting_float("ppm_target", 500)
	rows = []
	for supplier in names:
		f = frappe._dict(month_figures(supplier, start, end))
		score, grade = supplier_score(f.ppm, target, f.lot_acceptance, f.responsiveness)
		approval = frappe.get_all(
			"QMS Approved Supplier",
			filters={"supplier": supplier, "item": ["is", "not set"]},
			pluck="status",
			limit=1,
		)
		f.update(
			supplier=supplier,
			supplier_name=frappe.get_cached_value("Supplier", supplier, "supplier_name"),
			score=score,
			grade=grade,
			approval=approval[0] if approval else "",
			lot_acceptance=f.lot_acceptance if f.lot_acceptance is not None else None,
		)
		rows.append(f)
	rows.sort(key=lambda r: r.score)
	columns = [
		col("Supplier", "supplier", "Link", 150, "Supplier"),
		col("Name", "supplier_name", "Data", 170),
		col("Received", "received_qty", "Float", 100),
		col("Rejected", "rejected_qty", "Float", 95),
		col("PPM", "ppm", "Float", 90),
		col("Lots", "lots_inspected", "Int", 65),
		col("Accepted", "lots_accepted", "Int", 85),
		col("Lot Acceptance %", "lot_acceptance", "Percent", 125),
		col("NCRs", "ncr_count", "Int", 65),
		col("SCARs Due", "scars_issued", "Int", 85),
		col("On Time", "scars_on_time", "Int", 75),
		col("Score", "score", "Float", 75),
		col("Grade", "grade", "Data", 65),
		col("Approval", "approval", "Data", 100),
	]
	chart = {
		"data": {
			"labels": [r.supplier_name or r.supplier for r in rows[:15]],
			"datasets": [{"name": "PPM", "values": [flt(r.ppm, 0) for r in rows[:15]]}],
			"yMarkers": [{"label": _("Target"), "value": target}],
		},
		"type": "bar",
		"colors": ["#dc2626"],
	}
	return columns, rows, None, chart if rows else None
