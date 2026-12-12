# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt

from quality_one.utils.reports import col


def execute(filters=None):
	filters = frappe._dict(filters or {})
	query = {} if filters.get("include_inactive") else {"is_active": 1}
	for field in ("item", "capability_status"):
		if filters.get(field):
			query[field] = filters[field]
	rows = frappe.get_all(
		"QMS SPC Chart",
		filters=query,
		fields=[
			"name",
			"item",
			"characteristic",
			"chart_type",
			"subgroup_count",
			"process_mean",
			"sigma_within",
			"sigma_overall",
			"cp",
			"cpk",
			"pp",
			"ppk",
			"expected_ppm",
			"capability_status",
			"open_signals",
			"limits_frozen",
		],
		order_by="cpk asc",
	)
	columns = [
		col("Chart", "name", "Link", 180, "QMS SPC Chart"),
		col("Item", "item", "Link", 140, "Item"),
		col("Characteristic", "characteristic", "Link", 150, "QMS Inspection Characteristic"),
		col("Type", "chart_type", "Data", 70),
		col("Subgroups", "subgroup_count", "Int", 85),
		col("Mean", "process_mean", "Float", 90),
		col("Sigma Within", "sigma_within", "Float", 100),
		col("Sigma Overall", "sigma_overall", "Float", 100),
		col("Cp", "cp", "Float", 65),
		col("Cpk", "cpk", "Float", 65),
		col("Pp", "pp", "Float", 65),
		col("Ppk", "ppk", "Float", 65),
		col("Expected PPM", "expected_ppm", "Float", 105),
		col("Capability", "capability_status", "Data", 105),
		col("Open Signals", "open_signals", "Int", 95),
		col("Frozen Limits", "limits_frozen", "Check", 95),
	]
	rated = [r for r in rows if r.capability_status][:20]
	chart = {
		"data": {
			"labels": [r.name for r in rated],
			"datasets": [{"name": "Cpk", "values": [flt(r.cpk, 2) for r in rated]}],
			"yMarkers": [{"label": "1.33", "value": 1.33}, {"label": "1.0", "value": 1.0}],
		},
		"type": "bar",
		"colors": ["#1d4ed8"],
	}
	summary = [
		{
			"label": _("Capable"),
			"value": sum(1 for r in rows if r.capability_status == "Capable"),
			"indicator": "green",
		},
		{
			"label": _("Marginal"),
			"value": sum(1 for r in rows if r.capability_status == "Marginal"),
			"indicator": "orange",
		},
		{
			"label": _("Not Capable"),
			"value": sum(1 for r in rows if r.capability_status == "Not Capable"),
			"indicator": "red",
		},
	]
	return columns, rows, None, chart if rated else None, summary
