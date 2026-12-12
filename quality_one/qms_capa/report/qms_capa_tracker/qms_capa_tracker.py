# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import date_diff, getdate

from quality_one.utils.reports import col
from quality_one.utils.settings import today


def execute(filters=None):
	filters = frappe._dict(filters or {})
	query = {}
	if filters.get("status"):
		query["status"] = filters.status
	elif not filters.get("include_closed"):
		query["status"] = ["not in", ["Closed", "Cancelled"]]
	if filters.get("owner_user"):
		query["owner_user"] = filters.owner_user
	capas = frappe.get_all(
		"QMS CAPA",
		filters=query,
		fields=[
			"name",
			"title",
			"capa_type",
			"priority",
			"status",
			"discipline",
			"owner_user",
			"target_date",
			"creation",
			"closed_on",
			"effectiveness_due",
			"effectiveness_result",
			"recurrence_count",
			"source",
		],
		order_by="target_date asc",
	)
	day = getdate(today())
	actions = {}
	for a in frappe.get_all(
		"QMS CAPA Action",
		filters={"parenttype": "QMS CAPA", "parent": ["in", [c.name for c in capas] or [""]]},
		fields=["parent", "status", "due_date"],
	):
		s = actions.setdefault(a.parent, {"open": 0, "overdue": 0, "done": 0})
		if a.status == "Open":
			s["open"] += 1
			if a.due_date and getdate(a.due_date) < day:
				s["overdue"] += 1
		elif a.status == "Done":
			s["done"] += 1
	rows = []
	for c in capas:
		s = actions.get(c.name, {"open": 0, "overdue": 0, "done": 0})
		end = getdate(c.closed_on) if c.closed_on else day
		c.update(
			days_open=date_diff(end, getdate(c.creation)),
			actions_open=s["open"],
			actions_overdue=s["overdue"],
			actions_done=s["done"],
			late=1
			if c.status not in ("Closed", "Cancelled") and c.target_date and getdate(c.target_date) < day
			else 0,
		)
		if filters.get("overdue_only") and not (c.late or s["overdue"]):
			continue
		rows.append(c)
	columns = [
		col("CAPA", "name", "Link", 150, "QMS CAPA"),
		col("Title", "title", "Data", 220),
		col("Type", "capa_type", "Data", 90),
		col("Source", "source", "Data", 130),
		col("Priority", "priority", "Data", 75),
		col("Status", "status", "Data", 110),
		col("8D Step", "discipline", "Data", 170),
		col("Owner", "owner_user", "Link", 130, "User"),
		col("Target", "target_date", "Date", 95),
		col("Late", "late", "Check", 55),
		col("Days Open", "days_open", "Int", 85),
		col("Open Actions", "actions_open", "Int", 95),
		col("Overdue Actions", "actions_overdue", "Int", 110),
		col("Done Actions", "actions_done", "Int", 95),
		col("Effectiveness Due", "effectiveness_due", "Date", 120),
		col("Effectiveness", "effectiveness_result", "Data", 105),
		col("Recurrences", "recurrence_count", "Int", 95),
	]
	statuses = ["Open", "Containment", "Root Cause", "Action Plan", "Implementation", "Verification"]
	chart = {
		"data": {
			"labels": [_(s) for s in statuses],
			"datasets": [
				{"name": _("CAPAs"), "values": [sum(1 for r in rows if r.status == s) for s in statuses]}
			],
		},
		"type": "bar",
		"colors": ["#1d4ed8"],
	}
	return columns, rows, None, chart if rows else None
