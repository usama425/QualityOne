"""Gauges and calibration: status from the due date, as-found and as-left checks, and the inspections an
out-of-tolerance gauge may have spoiled."""

import frappe
from frappe import _
from frappe.utils import cint, escape_html, flt, getdate

from quality_one.utils.calculations import calibration_status, next_due, point_check, tur
from quality_one.utils.settings import setting, setting_int, today


def gauge_status(gauge) -> str:
	return calibration_status(
		getdate(gauge.next_due) if gauge.next_due else None,
		getdate(today()),
		setting_int("calibration_warning_days", 14),
		gauge.last_result or None,
	)


def refresh_gauge(name: str) -> str:
	gauge = frappe.get_doc("QMS Gauge", name)
	status = gauge_status(gauge)
	if status != gauge.calibration_status:
		frappe.db.set_value("QMS Gauge", name, "calibration_status", status, update_modified=False)
	return status


def refresh_all() -> dict:
	changed = {}
	for g in frappe.get_all(
		"QMS Gauge",
		filters={"lifecycle": "Active"},
		fields=["name", "next_due", "last_result", "calibration_status"],
	):
		status = gauge_status(g)
		if status != g.calibration_status:
			frappe.db.set_value("QMS Gauge", g.name, "calibration_status", status, update_modified=False)
			changed[g.name] = status
	return changed


def reference_points(text) -> list[float]:
	out = []
	for part in str(text or "").replace(",", "\n").split():
		try:
			out.append(float(part))
		except ValueError:
			frappe.throw(_("Check point {0} is not a number.").format(part))
	return out


def evaluate(cal) -> None:
	gauge = frappe.get_cached_doc("QMS Gauge", cal.gauge)
	if not cal.points and gauge.reference_points:
		for value in reference_points(gauge.reference_points):
			cal.append("points", {"reference_value": value, "tolerance": gauge.tolerance})
	found_ok = left_ok = bool(cal.points)
	for p in cal.points:
		if not flt(p.tolerance):
			p.tolerance = gauge.tolerance
		if not flt(p.tolerance):
			frappe.throw(_("Row {0}: set the tolerance.").format(p.idx))
		p.as_found_error, p.as_found_ok = point_check(p.reference_value, p.as_found, p.tolerance)
		if not p.adjusted:
			p.as_left = p.as_found
		p.as_left_error, p.as_left_ok = point_check(p.reference_value, p.as_left, p.tolerance)
		p.as_found_ok, p.as_left_ok = cint(p.as_found_ok), cint(p.as_left_ok)
		p.tur = flt(tur(p.tolerance, p.uncertainty) or 0, 2)
		found_ok = found_ok and p.as_found_ok
		left_ok = left_ok and p.as_left_ok
	cal.as_found_result = "Pass" if found_ok else "Fail"
	cal.result = "Pass" if left_ok else "Fail"
	cal.next_due = (
		next_due(getdate(cal.calibration_date), cint(gauge.calibration_interval_days)) if left_ok else None
	)


def previous_good(cal):
	"""Date of the last passing calibration before this one (the start of the suspect period)."""
	row = frappe.db.sql(
		"""select calibration_date from `tabQMS Calibration`
		where gauge = %s and docstatus = 1 and result = 'Pass' and name != %s and calibration_date <= %s
		order by calibration_date desc, creation desc limit 1""",
		(cal.gauge, cal.name or "", cal.calibration_date),
	)
	return row[0][0] if row else None


def find_impacts(gauge: str, since, until) -> list:
	"""Decided lots that used the gauge between the last good calibration and this one."""
	params = {"gauge": gauge, "until": until, "since": since or "1900-01-01"}
	return frappe.db.sql(
		"""select distinct l.name, l.item, l.batch_no, l.inspection_date, l.decision
		from `tabQMS Inspection Lot` l
		where l.docstatus = 1 and l.inspection_date >= %(since)s and l.inspection_date <= %(until)s
			and (exists (select 1 from `tabQMS Inspection Reading` r where r.parent = l.name and r.gauge = %(gauge)s)
				or exists (select 1 from `tabQMS Inspection Result` s where s.parent = l.name and s.gauge = %(gauge)s))
		order by l.inspection_date""",
		params,
		as_dict=True,
	)


def assess_impact(cal) -> None:
	cal.set("impacts", [])
	if cal.as_found_result != "Fail":
		cal.impact_since = None
		return
	cal.impact_since = previous_good(cal)
	for lot in find_impacts(cal.gauge, cal.impact_since, cal.calibration_date):
		cal.append(
			"impacts",
			{
				"inspection_lot": lot.name,
				"item": lot.item,
				"batch_no": lot.batch_no,
				"inspection_date": lot.inspection_date,
				"decision": lot.decision,
			},
		)


def update_gauge(cal, cancelled: bool = False) -> None:
	gauge = frappe.get_doc("QMS Gauge", cal.gauge)
	if cancelled:
		latest = frappe.get_all(
			"QMS Calibration",
			filters={"gauge": cal.gauge, "docstatus": 1, "name": ["!=", cal.name]},
			fields=["name", "calibration_date", "result", "next_due"],
			order_by="calibration_date desc, creation desc",
			limit=1,
		)
		latest = latest[0] if latest else frappe._dict()
		gauge.last_calibrated, gauge.last_result = latest.get("calibration_date"), latest.get("result")
		gauge.next_due, gauge.last_calibration = latest.get("next_due"), latest.get("name")
	else:
		gauge.last_calibrated = cal.calibration_date
		gauge.last_result = cal.result
		gauge.next_due = cal.next_due
		gauge.last_calibration = cal.name
	gauge.calibration_status = gauge_status(gauge)
	gauge.flags.ignore_permissions = True
	gauge.save()


def raise_impact_ncr(cal) -> str:
	from quality_one.utils.holds import create_hold

	if cal.impact_ncr:
		return cal.impact_ncr
	if not cal.impacts:
		frappe.throw(_("No inspections were made with this gauge in the suspect period."))
	rows = "".join(
		f"<li>{escape_html(i.inspection_lot)}: {escape_html(i.item or '')} {escape_html(i.batch_no or '')} ({i.inspection_date}, {escape_html(i.decision or '')})</li>"
		for i in cal.impacts
	)
	ncr = frappe.get_doc(
		{
			"doctype": "QMS Nonconformance",
			"source": "Calibration",
			"severity": "Major",
			"reference_doctype": cal.doctype,
			"reference_name": cal.name,
			"company": setting("company") or frappe.defaults.get_global_default("company"),
			"description": "<p>{0}</p><ul>{1}</ul>".format(
				escape_html(
					_(
						"Gauge {0} was out of tolerance as found on {1}. These inspections used it since {2}:"
					).format(cal.gauge, cal.calibration_date, cal.impact_since or _("it was first used"))
				),
				rows,
			),
		}
	)
	ncr.insert(ignore_permissions=True)
	for i in cal.impacts:
		if i.batch_no and i.decision == "Accept":
			create_hold(i.item, i.batch_no, None, "Calibration Impact", 0, "QMS Nonconformance", ncr.name)
	cal.db_set("impact_ncr", ncr.name)
	return ncr.name
