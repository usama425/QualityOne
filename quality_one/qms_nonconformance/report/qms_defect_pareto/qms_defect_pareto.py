# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt

from quality_one.utils.calculations import pareto
from quality_one.utils.reports import col, date_range

GROUPS = {
	"Defect": ("d.defect_code", "Defect", "Link", "QMS Defect Code"),
	"Category": ("c.category", "Category", "Data", None),
	"Item": ("n.item", "Item", "Link", "Item"),
	"Supplier": ("n.supplier", "Supplier", "Link", "Supplier"),
}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	start, end = date_range(filters)
	conditions = ["n.status != 'Cancelled'", "n.reported_on >= %(start)s", "n.reported_on < %(end)s"]
	params = {"start": start, "end": end}
	for field in ("source", "item", "supplier"):
		if filters.get(field):
			conditions.append(f"n.{field} = %({field})s")
			params[field] = filters[field]
	expr, label, fieldtype, options = GROUPS[filters.get("group_by") or "Defect"]
	data = frappe.db.sql(
		f"""select {expr} as grp, sum(ifnull(nullif(d.qty, 0), 1)) as qty, count(distinct n.name) as ncrs
		from `tabQMS NCR Defect` d
		join `tabQMS Nonconformance` n on n.name = d.parent and d.parenttype = 'QMS Nonconformance'
		left join `tabQMS Defect Code` c on c.name = d.defect_code
		where {" and ".join(conditions)} group by grp""",
		params,
		as_dict=True,
	)
	ncrs = {r.grp or _("(none)"): r.ncrs for r in data}
	names = {}
	if (filters.get("group_by") or "Defect") == "Defect":
		names = dict(frappe.get_all("QMS Defect Code", fields=["name", "defect_name"], as_list=True))
	rows = []
	for p in pareto({r.grp or _("(none)"): flt(r.qty) for r in data}):
		rows.append(
			{
				"grp": p["key"],
				"description": names.get(p["key"], ""),
				"qty": p["count"],
				"ncrs": ncrs.get(p["key"], 0),
				"pct": p["pct"],
				"cumulative_pct": p["cumulative_pct"],
				"vital_few": 1 if p["cumulative_pct"] - p["pct"] < 80 else 0,
			}
		)
	columns = [
		col(label, "grp", fieldtype, 160, options),
		col("Description", "description", "Data", 220),
		col("Defects", "qty", "Float", 90),
		col("NCRs", "ncrs", "Int", 70),
		col("% of Total", "pct", "Percent", 95),
		col("Cumulative %", "cumulative_pct", "Percent", 110),
		col("Vital Few", "vital_few", "Check", 80),
	]
	top = rows[:12]
	chart = {
		"data": {
			"labels": [r["description"] or str(r["grp"]) for r in top],
			"datasets": [
				{"name": _("Defects"), "chartType": "bar", "values": [r["qty"] for r in top]},
				{
					"name": _("Cumulative %"),
					"chartType": "line",
					"values": [flt(r["cumulative_pct"], 1) for r in top],
				},
			],
		},
		"type": "axis-mixed",
		"colors": ["#f59e0b", "#1d4ed8"],
	}
	return columns, rows, None, chart if rows else None
