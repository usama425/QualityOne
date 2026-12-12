# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import add_days, cint, date_diff, getdate

from quality_one.utils.reports import col
from quality_one.utils.settings import today


def execute(filters=None):
	filters = frappe._dict(filters or {})
	day = getdate(today())
	query = {"lifecycle": "Active"}
	for field in ("gauge_type", "custodian"):
		if filters.get(field):
			query[field] = filters[field]
	gauges = frappe.get_all(
		"QMS Gauge",
		filters=query,
		fields=[
			"name",
			"gauge_name",
			"gauge_type",
			"location",
			"custodian",
			"calibration_status",
			"last_calibrated",
			"last_result",
			"next_due",
			"provider",
			"supplier",
			"calibration_interval_days",
			"last_grr_pct",
		],
		order_by="next_due asc",
	)
	horizon = add_days(day, cint(filters.get("days") or 30))
	rows = []
	for g in gauges:
		g.days_left = date_diff(g.next_due, day) if g.next_due else None
		due = (
			not g.next_due
			or getdate(g.next_due) <= horizon
			or g.calibration_status in ("Failed", "Not Calibrated")
		)
		if filters.get("show_all") or due:
			rows.append(g)
	columns = [
		col("Gauge", "name", "Link", 120, "QMS Gauge"),
		col("Name", "gauge_name", "Data", 170),
		col("Type", "gauge_type", "Data", 110),
		col("Location", "location", "Data", 110),
		col("Custodian", "custodian", "Link", 130, "User"),
		col("Status", "calibration_status", "Data", 110),
		col("Last Calibrated", "last_calibrated", "Date", 115),
		col("Last Result", "last_result", "Data", 90),
		col("Next Due", "next_due", "Date", 95),
		col("Days Left", "days_left", "Int", 80),
		col("Interval (days)", "calibration_interval_days", "Int", 105),
		col("Provider", "provider", "Data", 85),
		col("Lab", "supplier", "Link", 120, "Supplier"),
		col("Last GRR %", "last_grr_pct", "Float", 90),
	]
	summary = [
		{
			"label": _("Overdue or failed"),
			"value": sum(1 for r in rows if r.calibration_status in ("Overdue", "Failed")),
			"indicator": "red",
		},
		{
			"label": _("Due soon"),
			"value": sum(1 for r in rows if r.calibration_status == "Due Soon"),
			"indicator": "orange",
		},
		{
			"label": _("Never calibrated"),
			"value": sum(1 for r in rows if r.calibration_status == "Not Calibrated"),
			"indicator": "gray",
		},
	]
	return columns, rows, None, None, summary
