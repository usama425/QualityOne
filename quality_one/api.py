"""Whitelisted endpoints for the desk forms, the inspection station, the quality cockpit and the supplier page."""

import json

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import add_days, cint, flt, getdate

from quality_one.utils.roles import require_engineer, require_manager, require_staff
from quality_one.utils.settings import company_currency, today

# ----------------------------------------------------------------------------- plans and lots


@frappe.whitelist()
def plan_preview(plan: str, lot_qty=1000):
	from quality_one.utils.plans import preview

	frappe.has_permission("QMS Inspection Plan", "read", plan, throw=True)
	return preview(plan, flt(lot_qty) or 1000)


@frappe.whitelist(methods=["POST"])
def copy_plan(plan: str, item: str, plan_name: str):
	require_engineer()
	source = frappe.get_doc("QMS Inspection Plan", plan)
	copy = frappe.copy_doc(source)
	copy.item = item
	copy.plan_name = plan_name
	copy.insert()
	return copy.name


@frappe.whitelist(methods=["POST"])
def ncr_from_lot(lot: str):
	from quality_one.utils.nonconformance import create_from_lot

	require_staff()
	doc = frappe.get_doc("QMS Inspection Lot", lot)
	if doc.docstatus != 1 or doc.status != "Rejected":
		frappe.throw(_("Only rejected lots raise nonconformances."))
	if doc.nonconformance:
		return doc.nonconformance
	name = create_from_lot(doc)
	doc.db_set("nonconformance", name)
	return name


@frappe.whitelist(methods=["POST"])
def ncr_from_signal(signal: str):
	from quality_one.utils.nonconformance import create_from_signal

	require_staff()
	doc = frappe.get_doc("QMS SPC Signal", signal)
	return doc.nonconformance or create_from_signal(doc)


# ----------------------------------------------------------------------------- inspection station


@frappe.whitelist()
def station_lots(stage: str | None = None, search: str | None = None):
	"""Lots waiting for readings, oldest first."""
	require_staff()
	filters = {"docstatus": 0}
	if stage:
		filters["stage"] = stage
	or_filters = None
	if search:
		like = f"%{search}%"
		or_filters = {
			"name": ["like", like],
			"item": ["like", like],
			"item_name": ["like", like],
			"batch_no": ["like", like],
		}
	return frappe.get_list(
		"QMS Inspection Lot",
		filters=filters,
		or_filters=or_filters,
		fields=[
			"name",
			"item",
			"item_name",
			"batch_no",
			"stage",
			"lot_qty",
			"uom",
			"sample_size",
			"status",
			"supplier",
			"creation",
			"severity",
		],
		order_by="creation asc",
		limit_page_length=50,
	)


@frappe.whitelist()
def lot_sheet(lot: str):
	from quality_one.utils.inspection import sheet

	return sheet(lot)


@frappe.whitelist(methods=["POST"])
def save_readings(lot: str, readings, gauges=None, submit=0):
	from quality_one.utils.inspection import save_readings as save

	require_staff()
	if isinstance(readings, str):
		readings = json.loads(readings)
	if isinstance(gauges, str):
		gauges = json.loads(gauges or "{}")
	return save(lot, readings, gauges or {}, bool(cint(submit)))


@frappe.whitelist()
def usable_gauges(gauge_type: str | None = None):
	filters = {"lifecycle": "Active", "calibration_status": ["in", ["Calibrated", "Due Soon"]]}
	if gauge_type:
		filters["gauge_type"] = gauge_type
	return frappe.get_list(
		"QMS Gauge", filters=filters, fields=["name", "gauge_name", "gauge_type", "next_due"], order_by="name"
	)


# ----------------------------------------------------------------------------- SPC


@frappe.whitelist()
def spc_chart_data(chart: str):
	from quality_one.utils.spc_engine import chart_data

	return chart_data(chart)


@frappe.whitelist(methods=["POST"])
def freeze_spc_limits(chart: str, freeze=1):
	from quality_one.utils.spc_engine import freeze_limits

	require_engineer()
	freeze_limits(chart, bool(cint(freeze)))


# ----------------------------------------------------------------------------- ERPNext forms


SUMMARY_DOCTYPES = (
	"Purchase Receipt",
	"Delivery Note",
	"Stock Entry",
	"Job Card",
	"Batch",
	"Item",
	"Supplier",
)


@frappe.whitelist()
def quality_summary(doctype: str, name: str):
	if doctype not in SUMMARY_DOCTYPES:
		frappe.throw(_("Not available for {0}.").format(doctype))
	frappe.has_permission(doctype, "read", name, throw=True)
	if not frappe.has_permission("QMS Inspection Lot", "read"):
		return {"lots": [], "holds": [], "ncrs": [], "extra": ""}
	lot_fields = ["name", "item", "batch_no", "stage", "status", "decision"]
	lot_filters = {"docstatus": ["<", 2]}
	hold_filters = {"status": "Active"}
	ncr_filters = {"status": ["not in", ["Closed", "Cancelled"]]}
	extra = ""
	if doctype in ("Purchase Receipt", "Delivery Note", "Stock Entry", "Job Card"):
		lot_filters.update(reference_doctype=doctype, reference_name=name)
		items = (
			list({d.item_code for d in frappe.get_doc(doctype, name).get("items", [])})
			if doctype != "Job Card"
			else [frappe.db.get_value("Job Card", name, "production_item")]
		)
		hold_filters["item"] = ["in", items or [""]]
	elif doctype == "Batch":
		lot_filters["batch_no"] = name
		hold_filters["batch_no"] = name
		ncr_filters["batch_no"] = name
		status = (
			frappe.db.get_value("Batch", name, "qms_quality_status")
			if frappe.db.has_column("Batch", "qms_quality_status")
			else ""
		)
		if status:
			extra = _("Quality status: {0}").format(f"<b>{frappe.utils.escape_html(_(status))}</b>")
	elif doctype == "Item":
		lot_filters["item"] = name
		hold_filters["item"] = name
		ncr_filters["item"] = name
		plans = frappe.db.count("QMS Inspection Plan", {"item": name, "is_active": 1})
		extra = _("{0} active inspection plan(s)").format(plans)
	else:
		lot_filters["supplier"] = name
		ncr_filters["supplier"] = name
		hold_filters = None
		card = frappe.get_all(
			"QMS Supplier Scorecard",
			filters={"supplier": name},
			fields=["period", "grade", "score", "ppm"],
			order_by="period desc",
			limit=1,
		)
		approval = frappe.get_all(
			"QMS Approved Supplier", filters={"supplier": name}, fields=["item", "status"]
		)
		parts = []
		if card:
			c = card[0]
			parts.append(
				_("Grade {0} ({1}, PPM {2}) for {3}").format(
					c.grade, flt(c.score, 1), cint(c.ppm), frappe.utils.formatdate(c.period, "MMM yyyy")
				)
			)
		if approval:
			parts.append(
				", ".join(
					f"{frappe.utils.escape_html(a.item or _('all items'))}: {_(a.status)}" for a in approval
				)
			)
		extra = " · ".join(parts)
	lots = frappe.get_all(
		"QMS Inspection Lot", filters=lot_filters, fields=lot_fields, order_by="creation desc", limit=20
	)
	if doctype in ("Purchase Receipt", "Delivery Note", "Stock Entry", "Job Card"):
		ncr_filters["inspection_lot"] = ["in", [x.name for x in lots] or [""]]
	holds = (
		frappe.get_all(
			"QMS Quality Hold", filters=hold_filters, fields=["name", "item", "batch_no", "reason"], limit=20
		)
		if hold_filters
		else []
	)
	ncrs = frappe.get_all(
		"QMS Nonconformance",
		filters=ncr_filters,
		fields=["name", "title", "severity", "status"],
		order_by="creation desc",
		limit=10,
	)
	return {"lots": lots, "holds": holds, "ncrs": ncrs, "extra": extra}


# ----------------------------------------------------------------------------- the quality cockpit


@frappe.whitelist()
def cockpit():
	from quality_one.utils.calculations import pareto
	from quality_one.utils.roles import ALL, has_any

	if not has_any(*ALL):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	day = getdate(today())
	since30 = add_days(day, -30)
	decided = frappe.db.sql(
		"""select count(*) as lots, sum(status = 'Accepted') as accepted from `tabQMS Inspection Lot`
		where docstatus = 1 and inspection_date >= %s and ifnull(reinspection_of, '') = ''""",
		since30,
		as_dict=True,
	)[0]
	month_start = day.replace(day=1)
	copq = frappe.db.sql(
		"""select sum(total_cost) from `tabQMS Nonconformance` where status != 'Cancelled' and reported_on >= %s""",
		month_start,
	)[0][0]
	kpis = {
		"pending_lots": frappe.db.count("QMS Inspection Lot", {"docstatus": 0}),
		"lot_acceptance": round(100 * cint(decided.accepted) / cint(decided.lots), 1)
		if cint(decided.lots)
		else None,
		"lots_30": cint(decided.lots),
		"active_holds": frappe.db.count("QMS Quality Hold", {"status": "Active"}),
		"open_ncrs": frappe.db.count("QMS Nonconformance", {"status": ["not in", ["Closed", "Cancelled"]]}),
		"critical_ncrs": frappe.db.count(
			"QMS Nonconformance", {"status": ["not in", ["Closed", "Cancelled"]], "severity": "Critical"}
		),
		"copq_month": flt(copq),
		"currency": company_currency(),
		"open_capas": frappe.db.count("QMS CAPA", {"status": ["not in", ["Closed", "Cancelled"]]}),
		"overdue_actions": frappe.db.sql(
			"""select count(*) from `tabQMS CAPA Action` a join `tabQMS CAPA` c on c.name = a.parent
			where a.status = 'Open' and a.due_date < %s and c.status not in ('Closed', 'Cancelled')""",
			day,
		)[0][0],
		"complaints_open": frappe.db.count(
			"QMS Customer Complaint", {"status": ["in", ["Open", "Investigating"]]}
		),
		"complaints_overdue": frappe.db.count(
			"QMS Customer Complaint",
			{"status": ["in", ["Open", "Investigating"]], "response_due": ["<", day]},
		),
		"scars_overdue": frappe.db.count(
			"QMS Supplier Corrective Action", {"status": "Sent", "response_due": ["<", day]}
		),
		"gauges_overdue": frappe.db.count(
			"QMS Gauge", {"lifecycle": "Active", "calibration_status": ["in", ["Overdue", "Failed"]]}
		),
		"gauges_due": frappe.db.count("QMS Gauge", {"lifecycle": "Active", "calibration_status": "Due Soon"}),
		"spc_signals": frappe.db.count("QMS SPC Signal", {"status": ["!=", "Closed"]}),
		"not_capable": frappe.db.count("QMS SPC Chart", {"is_active": 1, "capability_status": "Not Capable"}),
	}
	weeks = frappe.db.sql(
		"""select yearweek(inspection_date, 3) as wk, min(inspection_date) as first_day,
			sum(status = 'Accepted') as accepted, sum(status = 'Rejected') as rejected
		from `tabQMS Inspection Lot` where docstatus = 1 and inspection_date >= %s
		group by yearweek(inspection_date, 3) order by wk""",
		add_days(day, -7 * 12),
		as_dict=True,
	)
	defects = frappe.db.sql(
		"""select d.defect_code, max(d.defect_name) as defect_name, sum(ifnull(nullif(d.qty, 0), 1)) as qty
		from `tabQMS NCR Defect` d join `tabQMS Nonconformance` n on n.name = d.parent
		where n.reported_on >= %s and n.status != 'Cancelled' group by d.defect_code""",
		add_days(day, -90),
		as_dict=True,
	)
	names = {d.defect_code: d.defect_name for d in defects}
	top = pareto({d.defect_code: flt(d.qty) for d in defects})[:8]
	for row in top:
		row["label"] = names.get(row["key"]) or row["key"]
	lists = {
		"pending_lots": frappe.get_all(
			"QMS Inspection Lot",
			filters={"docstatus": 0},
			fields=["name", "item_name", "stage", "lot_qty", "creation", "status"],
			order_by="creation asc",
			limit=8,
		),
		"open_ncrs": frappe.get_all(
			"QMS Nonconformance",
			filters={"status": ["not in", ["Closed", "Cancelled"]]},
			fields=["name", "title", "severity", "status", "reported_on"],
			order_by="reported_on asc",
			limit=8,
		),
		"overdue_actions": frappe.db.sql(
			"""select c.name as capa, c.title, a.description, a.owner_user, a.due_date
			from `tabQMS CAPA Action` a join `tabQMS CAPA` c on c.name = a.parent
			where a.status = 'Open' and a.due_date < %s and c.status not in ('Closed', 'Cancelled')
			order by a.due_date limit 8""",
			day,
			as_dict=True,
		),
		"gauges": frappe.get_all(
			"QMS Gauge",
			filters={"lifecycle": "Active", "calibration_status": ["in", ["Overdue", "Failed", "Due Soon"]]},
			fields=["name", "gauge_name", "calibration_status", "next_due"],
			order_by="next_due asc",
			limit=8,
		),
		"suppliers": frappe.db.sql(
			"""select s.supplier, s.supplier_name, s.grade, s.score, s.ppm, s.period from `tabQMS Supplier Scorecard` s
			where s.period = (select max(period) from `tabQMS Supplier Scorecard`) order by s.score asc limit 8""",
			as_dict=True,
		),
		"signals": frappe.get_all(
			"QMS SPC Signal",
			filters={"status": ["!=", "Closed"]},
			fields=["name", "chart", "rule_text", "detected_on"],
			order_by="detected_on desc",
			limit=8,
		),
	}
	return {"kpis": kpis, "weeks": weeks, "pareto": top, "lists": lists}


# ----------------------------------------------------------------------------- supplier page (guest)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=60 * 10)
def scar_respond(token: str, data=None):
	from quality_one.utils.suppliers import respond

	if isinstance(data, str):
		data = json.loads(data or "{}")
	return respond(token, data or {})


# ----------------------------------------------------------------------------- settings buttons


@frappe.whitelist(methods=["POST"])
def run_daily():
	from quality_one.tasks import daily

	require_manager()
	daily()


@frappe.whitelist(methods=["POST"])
def load_demo():
	from quality_one.utils.demo import load

	require_manager()
	return load()
