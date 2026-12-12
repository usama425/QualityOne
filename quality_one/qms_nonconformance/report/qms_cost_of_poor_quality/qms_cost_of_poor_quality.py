# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt

from quality_one.utils.reports import col, date_range
from quality_one.utils.settings import company_currency

GROUPS = {
	"Month": ("date_format(n.reported_on, '%%Y-%%m')", "Month", "Data", None),
	"Item": ("n.item", "Item", "Link", "Item"),
	"Source": ("n.source", "Source", "Data", None),
	"Supplier": ("n.supplier", "Supplier", "Link", "Supplier"),
	"Failure Type": (
		"case when n.source = 'Customer Complaint' then 'External Failure' else 'Internal Failure' end",
		"Failure Type",
		"Data",
		None,
	),
}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	start, end = date_range(filters)
	conditions = ["n.status != 'Cancelled'", "n.reported_on >= %(start)s", "n.reported_on < %(end)s"]
	params = {"start": start, "end": end}
	for field in ("item", "supplier"):
		if filters.get(field):
			conditions.append(f"n.{field} = %({field})s")
			params[field] = filters[field]
	group = filters.get("group_by") or "Month"
	expr, label, fieldtype, options = GROUPS[group]
	rows = frappe.db.sql(
		f"""select {expr} as grp, count(*) as ncrs, sum(n.material_cost) as material, sum(n.labour_cost) as labour,
			sum(n.other_cost) as other, sum(n.total_cost) as total,
			sum(case when n.source = 'Customer Complaint' then n.total_cost else 0 end) as external,
			sum(n.qty_nonconforming) as qty
		from `tabQMS Nonconformance` n where {" and ".join(conditions)}
		group by grp order by {"grp" if group == "Month" else "total desc"}""",
		params,
		as_dict=True,
	)
	currency = company_currency()
	for r in rows:
		r.grp = r.grp or _("(none)")
		r.extra = flt(r.total) - flt(r.material) - flt(r.labour) - flt(r.other)
		r.currency = currency
	columns = [
		col(label, "grp", fieldtype, 180, options),
		col("NCRs", "ncrs", "Int", 70),
		col("Nonconforming Qty", "qty", "Float", 130),
		col("Material", "material", "Currency", 120, "currency"),
		col("Labour", "labour", "Currency", 110, "currency"),
		col("Other", "other", "Currency", 110, "currency"),
		col("Disposition Costs", "extra", "Currency", 130, "currency"),
		col("Total", "total", "Currency", 130, "currency"),
		col("External Failure", "external", "Currency", 130, "currency"),
		{"fieldname": "currency", "fieldtype": "Link", "options": "Currency", "hidden": 1},
	]
	chart = {
		"data": {
			"labels": [str(r.grp) for r in rows[:24]],
			"datasets": [
				{"name": _("Internal"), "values": [flt(r.total) - flt(r.external) for r in rows[:24]]},
				{"name": _("External"), "values": [flt(r.external) for r in rows[:24]]},
			],
		},
		"type": "bar",
		"barOptions": {"stacked": 1},
		"colors": ["#f59e0b", "#dc2626"],
		"fieldtype": "Currency",
	}
	total = sum(flt(r.total) for r in rows)
	summary = [
		{
			"label": _("Total Cost of Poor Quality"),
			"value": total,
			"datatype": "Currency",
			"currency": currency,
			"indicator": "red" if total else "green",
		},
		{"label": _("NCRs"), "value": sum(r.ncrs for r in rows), "indicator": "blue"},
	]
	return columns, rows, None, chart if rows else None, summary
