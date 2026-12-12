# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import cint, flt

from quality_one.utils.reports import col, date_range

GROUPS = {
	"Item": ("l.item", "Item", "Link", "Item"),
	"Supplier": ("l.supplier", "Supplier", "Link", "Supplier"),
	"Stage": ("l.stage", "Stage", "Data", None),
	"Inspector": ("l.inspector", "Inspector", "Link", "User"),
	"Month": ("date_format(l.inspection_date, '%%Y-%%m')", "Month", "Data", None),
}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	start, end = date_range(filters)
	conditions = ["l.docstatus = 1", "l.inspection_date >= %(start)s", "l.inspection_date < %(end)s"]
	params = {"start": start, "end": end}
	for field in ("stage", "item", "supplier"):
		if filters.get(field):
			conditions.append(f"l.{field} = %({field})s")
			params[field] = filters[field]
	if filters.get("gauge"):
		conditions.append(
			"""(exists (select 1 from `tabQMS Inspection Reading` r where r.parent = l.name and r.gauge = %(gauge)s)
			or exists (select 1 from `tabQMS Inspection Result` s where s.parent = l.name and s.gauge = %(gauge)s))"""
		)
		params["gauge"] = filters.gauge
	where = " and ".join(conditions)
	group_by = filters.get("group_by") or "Item"
	if group_by == "Lot":
		return lot_rows(where, params)
	expr, label, fieldtype, options = GROUPS[group_by]
	rows = frappe.db.sql(
		f"""select {expr} as grp, count(*) as lots, sum(l.status = 'Accepted') as accepted,
			sum(l.status = 'Rejected') as rejected, sum(l.sample_size) as inspected,
			sum(l.critical_defectives) as critical, sum(l.major_defectives) as major, sum(l.minor_defectives) as minor,
			sum(l.severity = 'Tightened') as tightened, sum(l.lot_qty) as lot_qty
		from `tabQMS Inspection Lot` l where {where} group by grp order by lots desc""",
		params,
		as_dict=True,
	)
	for r in rows:
		r.acceptance = 100 * flt(r.accepted) / cint(r.lots) if cint(r.lots) else 0
		r.grp = r.grp or _("(none)")
	columns = [
		col(label, "grp", fieldtype, 200, options),
		col("Lots", "lots", "Int", 70),
		col("Accepted", "accepted", "Int", 85),
		col("Rejected", "rejected", "Int", 85),
		col("Acceptance %", "acceptance", "Percent", 110),
		col("Units Inspected", "inspected", "Int", 120),
		col("Critical", "critical", "Int", 75),
		col("Major", "major", "Int", 70),
		col("Minor", "minor", "Int", 70),
		col("On Tightened", "tightened", "Int", 105),
		col("Quantity", "lot_qty", "Float", 100),
	]
	top = rows[:15]
	chart = {
		"data": {
			"labels": [str(r.grp) for r in top],
			"datasets": [
				{"name": _("Accepted"), "values": [cint(r.accepted) for r in top]},
				{"name": _("Rejected"), "values": [cint(r.rejected) for r in top]},
			],
		},
		"type": "bar",
		"barOptions": {"stacked": 1},
		"colors": ["#16a34a", "#dc2626"],
	}
	total = sum(cint(r.lots) for r in rows)
	accepted = sum(cint(r.accepted) for r in rows)
	summary = [
		{"label": _("Lots"), "value": total, "indicator": "blue"},
		{
			"label": _("Acceptance"),
			"value": f"{flt(100 * accepted / total, 1) if total else 0}%",
			"indicator": "green" if not total or accepted / total >= 0.95 else "red",
		},
	]
	return columns, rows, None, chart, summary


def lot_rows(where, params):
	rows = frappe.db.sql(
		f"""select l.name, l.inspection_date, l.stage, l.item, l.batch_no, l.supplier, l.lot_qty, l.sample_size,
			l.severity, l.status, l.critical_defectives, l.major_defectives, l.minor_defectives, l.inspector, l.nonconformance
		from `tabQMS Inspection Lot` l where {where} order by l.inspection_date desc, l.name desc""",
		params,
		as_dict=True,
	)
	columns = [
		col("Lot", "name", "Link", 150, "QMS Inspection Lot"),
		col("Date", "inspection_date", "Date", 95),
		col("Stage", "stage", "Data", 90),
		col("Item", "item", "Link", 150, "Item"),
		col("Batch", "batch_no", "Link", 120, "Batch"),
		col("Supplier", "supplier", "Link", 140, "Supplier"),
		col("Lot Size", "lot_qty", "Float", 90),
		col("Sample", "sample_size", "Int", 70),
		col("Severity", "severity", "Data", 90),
		col("Status", "status", "Data", 90),
		col("Critical", "critical_defectives", "Int", 70),
		col("Major", "major_defectives", "Int", 65),
		col("Minor", "minor_defectives", "Int", 65),
		col("Inspector", "inspector", "Link", 130, "User"),
		col("NCR", "nonconformance", "Link", 140, "QMS Nonconformance"),
	]
	return columns, rows
