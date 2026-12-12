"""Nonconformances: raising them from lots, SPC signals, complaints and calibrations, MRB dispositions that
move stock or ask for reinspection, cost of poor quality and closing."""

import frappe
from frappe import _
from frappe.utils import add_days, escape_html, flt, getdate, now_datetime

from quality_one.utils.calculations import disposition_complete, worst_severity
from quality_one.utils.holds import create_hold, release_hold, set_batch_status
from quality_one.utils.settings import setting, setting_int, today

STAGE_SOURCE = {
	"Incoming": "Incoming Inspection",
	"In-Process": "In-Process Inspection",
	"Final": "Final Inspection",
	"Outgoing": "Outgoing Inspection",
}


def _insert(doc: dict) -> str:
	ncr = frappe.get_doc(dict(doctype="QMS Nonconformance", **doc))
	ncr.insert(ignore_permissions=True)
	return ncr.name


def create_from_lot(lot) -> str:
	"""A rejected lot becomes one nonconformance for the whole lot, with a defect row per defect found."""
	failed = [r for r in lot.readings if r.result == "Fail"]
	classes = {r.characteristic: r.defect_class for r in lot.results}
	defects: dict = {}
	unnamed = []
	for r in failed:
		code = r.defect_code or (
			"DIM-OOT"
			if frappe.db.get_value("QMS Inspection Characteristic", r.characteristic, "characteristic_type")
			== "Variable"
			and frappe.db.exists("QMS Defect Code", "DIM-OOT")
			else None
		)
		if code:
			key = (code, r.characteristic)
			defects[key] = defects.get(key, 0) + 1
		else:
			unnamed.append(r.characteristic)
	failing = [r for r in lot.results if r.result == "Fail"]
	lines = "".join(
		f"<li>{escape_html(r.characteristic)}: {int(r.nonconforming or 0)} of {int(r.measured or 0)} nonconforming</li>"
		for r in failing
	)
	description = (
		f"<p>{escape_html(_('Lot {0} was rejected: {1}').format(lot.name, lot.decision_reason or ''))}</p>"
		+ (f"<ul>{lines}</ul>" if lines else "")
	)
	severity = worst_severity(classes.get(r.characteristic) for r in failed) or "Major"
	return _insert(
		{
			"source": STAGE_SOURCE.get(lot.stage, "Internal"),
			"severity": severity,
			"item": lot.item,
			"qty_nonconforming": lot.lot_qty,
			"uom": lot.uom,
			"batch_no": lot.batch_no,
			"warehouse": lot.warehouse,
			"supplier": lot.supplier,
			"customer": lot.customer,
			"inspection_lot": lot.name,
			"work_order": lot.work_order,
			"operation": lot.operation,
			"quality_hold": lot.quality_hold,
			"company": setting("company") or frappe.defaults.get_global_default("company"),
			"description": description,
			"defects": [
				{"defect_code": code, "characteristic": char, "qty": qty}
				for (code, char), qty in defects.items()
			],
		}
	)


def create_from_signal(signal) -> str:
	chart = frappe.get_cached_doc("QMS SPC Chart", signal.chart)
	name = _insert(
		{
			"source": "SPC Signal",
			"severity": "Minor",
			"item": chart.item,
			"inspection_lot": frappe.db.get_value("QMS SPC Subgroup", signal.subgroup, "inspection_lot"),
			"reference_doctype": "QMS SPC Signal",
			"reference_name": signal.name,
			"company": setting("company") or frappe.defaults.get_global_default("company"),
			"description": "<p>{0}</p>".format(
				escape_html(_("SPC chart {0}: {1}").format(chart.name, signal.rule_text or ""))
			),
		}
	)
	frappe.db.set_value("QMS SPC Signal", signal.name, "nonconformance", name, update_modified=False)
	return name


def create_from_complaint(complaint) -> str:
	return _insert(
		{
			"source": "Customer Complaint",
			"severity": complaint.severity,
			"item": complaint.item,
			"batch_no": complaint.batch_no,
			"qty_nonconforming": complaint.qty_affected,
			"uom": complaint.uom,
			"customer": complaint.customer,
			"customer_complaint": complaint.name,
			"company": complaint.company or setting("company"),
			"description": complaint.description or complaint.name,
		}
	)


# ----------------------------------------------------------------------------- the NCR document


def compute(ncr) -> None:
	from quality_one.utils.calculations import ncr_cost, needs_mrb

	ncr.mrb_required = 1 if needs_mrb(ncr.severity, bool(setting_int("minor_needs_mrb"))) else 0
	rate = valuation_rate(ncr.item, ncr.warehouse)
	ncr.material_cost = ncr_cost([r.as_dict() for r in ncr.dispositions], rate)
	extra = sum(flt(r.cost) for r in ncr.dispositions if r.status != "Cancelled")
	ncr.total_cost = flt(ncr.material_cost) + flt(ncr.labour_cost) + flt(ncr.other_cost) + extra
	if not ncr.title:
		# fetched names are filled after validate on insert, so look them up
		item = ncr.item_name or (frappe.get_cached_value("Item", ncr.item, "item_name") if ncr.item else None)
		first = None
		if ncr.defects:
			d = ncr.defects[0]
			first = (
				d.defect_name
				or frappe.get_cached_value("QMS Defect Code", d.defect_code, "defect_name")
				or d.defect_code
			)
		ncr.title = ": ".join(x for x in (item or ncr.item, first or _(ncr.source)) if x)[:140]


def valuation_rate(item: str | None, warehouse: str | None) -> float:
	if not item:
		return 0.0
	rate = (
		frappe.db.get_value("Bin", {"item_code": item, "warehouse": warehouse}, "valuation_rate")
		if warehouse
		else None
	)
	return flt(rate) or flt(frappe.db.get_value("Item", item, "valuation_rate"))


def repeat_count(ncr) -> int:
	codes = [d.defect_code for d in ncr.defects if d.defect_code]
	if not ncr.item or not codes:
		return 0
	since = add_days(getdate(ncr.reported_on or today()), -setting_int("repeat_window_days", 90))
	return frappe.db.sql(
		"""select count(distinct n.name) from `tabQMS Nonconformance` n
		join `tabQMS NCR Defect` d on d.parent = n.name and d.parenttype = 'QMS Nonconformance'
		where n.item = %s and d.defect_code in %s and n.reported_on >= %s and n.name != %s and n.status != 'Cancelled'""",
		(ncr.item, tuple(codes), since, ncr.name or ""),
	)[0][0]


def after_insert(ncr) -> None:
	updates = {}
	if not ncr.quality_hold and ncr.item and ncr.warehouse:
		updates["quality_hold"] = create_hold(
			ncr.item,
			ncr.batch_no,
			ncr.warehouse,
			"Nonconformance",
			ncr.qty_nonconforming,
			"QMS Nonconformance",
			ncr.name,
		)
	repeats = repeat_count(ncr)
	updates["repeat_count"] = repeats
	threshold = setting_int("repeat_threshold", 3)
	if (ncr.severity == "Critical" and setting_int("capa_on_critical", 1)) or (
		threshold and repeats + 1 >= threshold
	):
		updates["capa_required"] = 1
	ncr.db_set(updates, update_modified=False)
	set_batch_status(ncr.batch_no)
	from quality_one.utils.notify import ncr_raised

	ncr_raised(ncr)


def approve(ncr, comment: str | None = None) -> None:
	from quality_one.utils.roles import require_manager

	require_manager()
	if not [r for r in ncr.dispositions if r.status != "Cancelled"]:
		frappe.throw(_("Add the dispositions first."))
	ncr.mrb_approved_by = frappe.session.user
	ncr.mrb_approved_on = now_datetime()
	if comment:
		ncr.mrb_comment = comment
	ncr.status = "Disposition Approved"
	ncr.save()


def execute(ncr, row_name: str) -> dict:
	"""Carry out one disposition row: release, move stock, return it or ask for reinspection."""
	from quality_one.utils import erpnext

	row = next((r for r in ncr.dispositions if r.name == row_name), None)
	if not row:
		frappe.throw(_("Disposition row not found."))
	if row.status != "Planned":
		frappe.throw(_("This disposition is already {0}.").format(_(row.status)))
	if ncr.mrb_required and not ncr.mrb_approved_by:
		frappe.throw(_("A QMS Manager must approve the dispositions first (MRB)."))
	if ncr.status in ("Closed", "Cancelled"):
		frappe.throw(_("The nonconformance is {0}.").format(_(ncr.status)))
	result = {}
	if row.disposition == "Use As Is":
		row.status = "Done"
	elif row.disposition in ("Scrap", "Return to Supplier", "Rework"):
		if not ncr.item:
			frappe.throw(_("Set the item first."))
		receipt = None
		if row.disposition == "Return to Supplier" and ncr.inspection_lot:
			lot = frappe.db.get_value(
				"QMS Inspection Lot",
				ncr.inspection_lot,
				["reference_doctype", "reference_name", "reference_row"],
				as_dict=True,
			)
			if lot and lot.reference_doctype == "Purchase Receipt":
				receipt = lot
		if receipt:
			doc = erpnext.make_purchase_return(
				receipt.reference_name, receipt.reference_row, ncr.item, row.qty, ncr.batch_no, ncr.name
			)
		else:
			if not ncr.warehouse:
				frappe.throw(_("Set the warehouse that holds the nonconforming stock."))
			target = erpnext.scrap_or_rework_warehouse(row.disposition)
			if row.disposition != "Scrap" and not target:
				frappe.throw(
					_("Set the {0} warehouse in QualityOne Settings.").format(
						_("rejected") if row.disposition == "Return to Supplier" else _("rework")
					)
				)
			doc = erpnext.make_stock_entry(
				ncr.item, row.qty, ncr.warehouse, target, ncr.batch_no, ncr.name, ncr.company
			)
		row.reference_doctype, row.reference_name = doc.doctype, doc.name
		if row.disposition == "Rework":
			row.status = "In Progress"
			lot = reinspection_lot(
				ncr, row, warehouse=erpnext.scrap_or_rework_warehouse("Rework") or ncr.warehouse
			)
			result["lot"] = lot.name if lot else None
		else:
			row.status = "Done" if doc.docstatus == 1 else "In Progress"
		result["document"] = (doc.doctype, doc.name)
	elif row.disposition == "Sort and Reinspect":
		lot = reinspection_lot(ncr, row, warehouse=ncr.warehouse, sampling_method="100% Inspection")
		if not lot:
			frappe.throw(_("{0} has no inspection plan to reinspect against.").format(ncr.item))
		row.reference_doctype, row.reference_name = "QMS Inspection Lot", lot.name
		row.status = "In Progress"
		result["lot"] = lot.name
	row.executed_by = frappe.session.user
	row.executed_on = now_datetime()
	ncr.save()
	return result


def reinspection_lot(ncr, row, warehouse=None, sampling_method=None):
	from quality_one.utils.inspection import create_lot
	from quality_one.utils.plans import find_plan

	stage = "Final"
	if ncr.inspection_lot:
		stage = frappe.db.get_value("QMS Inspection Lot", ncr.inspection_lot, "stage") or stage
	plan = (
		find_plan(ncr.item, stage, ncr.supplier)
		or find_plan(ncr.item, "Final")
		or find_plan(ncr.item, "Incoming", ncr.supplier)
	)
	if not plan:
		return None
	stage = frappe.db.get_value("QMS Inspection Plan", plan, "stage")
	return create_lot(
		ncr.item,
		stage,
		row.qty,
		plan=plan,
		supplier=ncr.supplier,
		customer=ncr.customer,
		batch_no=ncr.batch_no,
		warehouse=warehouse,
		uom=ncr.uom,
		reference=("QMS Nonconformance", ncr.name, row.name),
		reinspection_of=ncr.name,
		sampling_method=sampling_method,
	)


def reinspection_done(lot) -> None:
	ncr = frappe.get_doc("QMS Nonconformance", lot.reinspection_of)
	for row in ncr.dispositions:
		if row.name == lot.reference_row or (
			row.reference_doctype == "QMS Inspection Lot" and row.reference_name == lot.name
		):
			if lot.decision == "Accept":
				row.status = "Done"
			else:
				ncr.add_comment(
					"Comment",
					_("Reinspection lot {0} was rejected again; add another disposition.").format(lot.name),
				)
	ncr.flags.ignore_permissions = True
	ncr.save()


def disposition_document_changed(doc, submitted: bool) -> None:
	"""A stock entry or return made by a disposition was submitted or cancelled."""
	name = doc.get("qms_nonconformance")
	if not name or not frappe.db.exists("QMS Nonconformance", name):
		return
	ncr = frappe.get_doc("QMS Nonconformance", name)
	changed = False
	for row in ncr.dispositions:
		if row.reference_doctype == doc.doctype and row.reference_name == doc.name:
			if row.disposition == "Rework":
				continue
			row.status = "Done" if submitted else "In Progress"
			changed = True
	if changed:
		ncr.flags.ignore_permissions = True
		ncr.save()


def close(ncr, note: str | None = None) -> None:
	problems = []
	if ncr.mrb_required and not ncr.mrb_approved_by:
		problems.append(_("the dispositions are not approved"))
	if not disposition_complete(ncr.qty_nonconforming, [r.as_dict() for r in ncr.dispositions]):
		problems.append(_("the dispositions do not cover the quantity or are not all done"))
	if ncr.capa_required and not ncr.capa:
		problems.append(_("a CAPA is required"))
	if problems:
		frappe.throw(_("The nonconformance cannot be closed: {0}.").format(", ".join(problems)))
	ncr.status = "Closed"
	ncr.closed_on = today()
	ncr.closed_by = frappe.session.user
	if note:
		ncr.closure_note = note
	ncr.save()
	release_hold(ncr.quality_hold, _("Nonconformance {0} closed").format(ncr.name))
	for hold in frappe.get_all(
		"QMS Quality Hold",
		filters={"reference_doctype": "QMS Nonconformance", "reference_name": ncr.name, "status": "Active"},
		pluck="name",
	):
		release_hold(hold, _("Nonconformance {0} closed").format(ncr.name))
	set_batch_status(ncr.batch_no)
