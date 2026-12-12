# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import date_diff, getdate

from quality_one.utils.calculations import AGE_BUCKETS, age_bucket
from quality_one.utils.reports import col
from quality_one.utils.settings import today


def execute(filters=None):
	filters = frappe._dict(filters or {})
	query = {"status": ["not in", ["Closed", "Cancelled"]]}
	for field in ("severity", "source", "owner_user", "item"):
		if filters.get(field):
			query[field] = filters[field]
	rows = frappe.get_all(
		"QMS Nonconformance",
		filters=query,
		fields=[
			"name",
			"title",
			"reported_on",
			"severity",
			"source",
			"status",
			"item",
			"supplier",
			"owner_user",
			"qty_nonconforming",
			"mrb_required",
			"mrb_approved_by",
			"capa",
			"total_cost",
		],
		order_by="reported_on asc",
	)
	day = getdate(today())
	for r in rows:
		r.age = date_diff(day, r.reported_on)
		r.bucket = age_bucket(r.age)
		r.waiting_for = (
			_("MRB approval")
			if r.mrb_required and not r.mrb_approved_by and r.status == "Under Review"
			else (_("Dispositions") if r.status == "Open" else _("Execution and closing"))
		)
	columns = [
		col("NCR", "name", "Link", 150, "QMS Nonconformance"),
		col("Title", "title", "Data", 220),
		col("Reported", "reported_on", "Date", 95),
		col("Age (days)", "age", "Int", 85),
		col("Age", "bucket", "Data", 100),
		col("Severity", "severity", "Data", 80),
		col("Source", "source", "Data", 140),
		col("Status", "status", "Data", 130),
		col("Waiting For", "waiting_for", "Data", 150),
		col("Item", "item", "Link", 130, "Item"),
		col("Supplier", "supplier", "Link", 130, "Supplier"),
		col("Owner", "owner_user", "Link", 130, "User"),
		col("CAPA", "capa", "Link", 140, "QMS CAPA"),
	]
	labels = [label for _upper, label in AGE_BUCKETS]
	chart = {
		"data": {
			"labels": [_(x) for x in labels],
			"datasets": [
				{"name": _("Open NCRs"), "values": [sum(1 for r in rows if r.bucket == x) for x in labels]}
			],
		},
		"type": "bar",
		"colors": ["#f97316"],
	}
	return columns, rows, None, chart if rows else None
