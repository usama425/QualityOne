"""Inspection lots: creating them, applying the plan, judging the readings and what the decision sets off."""

import json

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate

from quality_one.utils import sampling
from quality_one.utils.calculations import conforms, gauge_usable, limits_of, summarise
from quality_one.utils.holds import create_hold, reactivate_hold, release_hold, set_batch_status
from quality_one.utils.plans import characteristic_sample, class_plans, find_plan, lot_units
from quality_one.utils.settings import setting_int, today

STATE_FIELDS = (
	"severity",
	"consecutive_accepted",
	"switching_score",
	"rejected_on_tightened",
	"recent_results",
)


def create_lot(
	item: str,
	stage: str,
	lot_qty: float,
	plan: str | None = None,
	supplier: str | None = None,
	customer: str | None = None,
	batch_no: str | None = None,
	warehouse: str | None = None,
	uom: str | None = None,
	reference: tuple | None = None,
	work_order: str | None = None,
	operation: str | None = None,
	reinspection_of: str | None = None,
	sampling_method: str | None = None,
):
	"""Make a lot for the active plan of the item at this stage (None when the item has no plan)."""
	plan = plan or find_plan(item, stage, supplier, operation)
	if not plan or flt(lot_qty) <= 0:
		return None
	reference = reference or (None, None, None)
	lot = frappe.get_doc(
		{
			"doctype": "QMS Inspection Lot",
			"stage": stage,
			"inspection_plan": plan,
			"item": item,
			"lot_qty": flt(lot_qty),
			"uom": uom or frappe.get_cached_value("Item", item, "stock_uom"),
			"supplier": supplier,
			"customer": customer,
			"batch_no": batch_no,
			"warehouse": warehouse,
			"reference_doctype": reference[0],
			"reference_name": reference[1],
			"reference_row": reference[2] if len(reference) > 2 else None,
			"work_order": work_order,
			"operation": operation,
			"reinspection_of": reinspection_of,
			"sampling_method": sampling_method,
		}
	)
	lot.insert(ignore_permissions=True)
	return lot


# ----------------------------------------------------------------------------- sampling


def get_state(plan: str, item: str, supplier: str | None, create: bool = False):
	filters = {"inspection_plan": plan, "item": item, "supplier": supplier or ["is", "not set"]}
	name = frappe.db.get_value("QMS Sampling State", filters)
	if name:
		return frappe.get_doc("QMS Sampling State", name)
	if not create:
		return None
	state = frappe.get_doc(
		{
			"doctype": "QMS Sampling State",
			"inspection_plan": plan,
			"item": item,
			"supplier": supplier,
			"severity": "Normal",
		}
	)
	state.insert(ignore_permissions=True)
	return state


def apply_plan(lot) -> None:
	"""Set the sampling plan and the result rows of a lot from its inspection plan and switching state."""
	plan = frappe.get_doc("QMS Inspection Plan", lot.inspection_plan)
	if plan.item != lot.item:
		frappe.throw(_("Plan {0} is for {1}, not {2}.").format(plan.name, plan.item, lot.item))
	if plan.stage != lot.stage:
		frappe.throw(_("Plan {0} is for {1} inspection.").format(plan.name, _(plan.stage)))
	method = lot.sampling_method if lot.sampling_method == "100% Inspection" else plan.sampling_method
	severity, note = "Normal", None
	if method == "AQL" and plan.use_switching_rules:
		state = get_state(plan.name, lot.item, lot.supplier)
		if state and state.severity in ("Tightened", "Reduced"):
			severity = state.severity
		elif state and state.severity == "Discontinued":
			severity = "Tightened"
			note = _(
				"Supplier discontinued: lots stay on tightened inspection until corrective action is accepted"
			)
	if method != plan.sampling_method:
		plan = frappe.copy_doc(plan)
		plan.sampling_method = method
	cp = class_plans(plan, lot.lot_qty, severity)
	lot.sampling_method = method
	lot.severity = severity
	lot.inspection_level = plan.inspection_level if method == "AQL" else ""
	lot.code_letter = cp["letter"]
	lot.sample_size = cp["sample_size"]
	if note:
		lot.switch_note = note
	for cls in ("Critical", "Major", "Minor"):
		c = cp["classes"].get(cls) or {"n": 0, "ac": 0, "re": 0}
		key = cls.lower()
		lot.set(f"{key}_n", c["n"])
		lot.set(f"{key}_ac", c["ac"])
		lot.set(f"{key}_re", c["re"])
	units = lot_units(lot.lot_qty)
	lot.set("results", [])
	for row in plan.characteristics:
		lot.append(
			"results",
			{
				"characteristic": row.characteristic,
				"characteristic_type": row.characteristic_type,
				"defect_class": row.defect_class,
				"nominal": row.nominal,
				"has_lsl": row.has_lsl,
				"lsl": row.lsl,
				"has_usl": row.has_usl,
				"usl": row.usl,
				"uom": row.uom,
				"sampling": row.sampling or "Lot Plan",
				"sample_size": characteristic_sample(row, cp["classes"], units),
				"spc": row.spc,
				"instructions": row.instructions,
				"result": "Pending",
			},
		)


def class_limits(lot) -> dict:
	out = {}
	for cls in ("Critical", "Major", "Minor"):
		key = cls.lower()
		if cint(lot.get(f"{key}_n")):
			out[cls] = {
				"n": cint(lot.get(f"{key}_n")),
				"ac": cint(lot.get(f"{key}_ac")),
				"re": cint(lot.get(f"{key}_re")),
			}
	return out


# ----------------------------------------------------------------------------- judging


def check_gauges(lot) -> None:
	if not setting_int("block_overdue_gauges", 1):
		return
	gauges = {r.gauge for r in lot.readings if r.gauge} | {r.gauge for r in lot.results if r.gauge}
	for gauge in gauges:
		info = frappe.get_cached_value(
			"QMS Gauge", gauge, ["lifecycle", "calibration_status", "next_due"], as_dict=True
		)
		if not info:
			continue
		on = getdate(lot.inspection_date or today())
		due = getdate(info.next_due) if info.next_due else None
		usable = gauge_usable(info.lifecycle, info.calibration_status) and (not due or on <= due)
		if not usable:
			frappe.throw(
				_("Gauge {0} cannot be used: it is {1}.").format(
					gauge, _(info.calibration_status if info.lifecycle == "Active" else info.lifecycle)
				),
				title=_("Gauge Not Usable"),
			)


def evaluate(lot) -> None:
	"""Work out each reading, each characteristic and the lot decision from the readings entered so far."""
	results = {r.characteristic: r for r in lot.results}
	seen = set()
	by_char: dict = {}
	for reading in lot.readings:
		res = results.get(reading.characteristic)
		if not res:
			frappe.throw(
				_("Reading row {0}: {1} is not in the plan of this lot.").format(
					reading.idx, reading.characteristic
				)
			)
		if cint(reading.sample_no) < 1 or cint(reading.sample_no) > cint(res.sample_size):
			frappe.throw(
				_("Reading row {0}: unit {1} is outside the {2} units to inspect for {3}.").format(
					reading.idx, reading.sample_no, res.sample_size, reading.characteristic
				)
			)
		key = (cint(reading.sample_no), reading.characteristic)
		if key in seen:
			frappe.throw(
				_("Unit {0} has two readings for {1}.").format(reading.sample_no, reading.characteristic)
			)
		seen.add(key)
		if res.characteristic_type != "Attribute":
			lsl, usl = limits_of(res)
			reading.result = "Pass" if conforms(reading.value, lsl, usl) else "Fail"
		if not res.gauge and reading.gauge:
			res.gauge = reading.gauge
		if reading.result:
			by_char.setdefault(reading.characteristic, []).append(reading)

	fixed_failures = 0
	complete = True
	for res in lot.results:
		rows = by_char.get(res.characteristic, [])
		if res.characteristic_type != "Attribute":
			lsl, usl = limits_of(res)
			s = summarise([r.value for r in rows], lsl, usl)
			res.update(s)
		else:
			res.measured = len(rows)
			res.nonconforming = sum(1 for r in rows if r.result == "Fail")
			res.mean = res.std_dev = res.min_value = res.max_value = 0
		done = cint(res.measured) >= cint(res.sample_size)
		complete = complete and done
		if cint(res.nonconforming):
			res.result = "Fail"
		else:
			res.result = "Pass" if done and cint(res.sample_size) else "Pending"
		if res.sampling == "Fixed" and cint(res.nonconforming):
			fixed_failures += 1

	classes = class_limits(lot)
	lot_plan_chars = {r.characteristic: r.defect_class for r in lot.results if r.sampling != "Fixed"}
	counts = sampling.count_defectives(
		[
			{
				"sample_no": r.sample_no,
				"defect_class": lot_plan_chars[r.characteristic],
				"conforming": r.result != "Fail",
			}
			for rows in by_char.values()
			for r in rows
			if r.characteristic in lot_plan_chars
		],
		{cls: c["n"] for cls, c in classes.items()},
	)
	lot.critical_defectives = counts.get("Critical", 0)
	lot.major_defectives = counts.get("Major", 0)
	lot.minor_defectives = counts.get("Minor", 0)
	lot.fixed_failures = fixed_failures
	decision, reasons = sampling.judge(counts, classes, fixed_failures)
	if decision == "Reject":
		lot.decision = "Reject"
		lot.decision_reason = "; ".join(reasons)
	elif complete:
		lot.decision = "Accept"
		lot.decision_reason = _("Every class within its acceptance number")
	else:
		lot.decision = ""
		missing = sum(max(cint(r.sample_size) - cint(r.measured), 0) for r in lot.results)
		lot.decision_reason = _("{0} reading(s) still to enter").format(missing)
	if lot.docstatus == 0:
		lot.status = "In Progress" if lot.readings else "Pending"


# ----------------------------------------------------------------------------- after the decision


def hold_on_insert(lot) -> None:
	previous = (
		frappe.db.get_value("QMS Inspection Lot", lot.amended_from, "quality_hold")
		if lot.amended_from
		else None
	)
	if previous and frappe.db.exists("QMS Quality Hold", previous):
		# an amended lot takes over the hold of the lot it replaces
		frappe.db.set_value(
			"QMS Quality Hold",
			previous,
			{"reference_doctype": lot.doctype, "reference_name": lot.name, "status": "Active"},
		)
		lot.db_set("quality_hold", previous, update_modified=False)
		set_batch_status(lot.batch_no)
		return
	plan = frappe.get_cached_doc("QMS Inspection Plan", lot.inspection_plan)
	if plan.hold_until_accepted and lot.stage in ("Incoming", "Final") and lot.warehouse:
		name = create_hold(
			lot.item,
			lot.batch_no,
			lot.warehouse,
			"Pending Inspection",
			lot.lot_qty,
			"QMS Inspection Lot",
			lot.name,
		)
		lot.db_set("quality_hold", name, update_modified=False)
		set_batch_status(lot.batch_no)


def on_submit(lot) -> None:
	accepted = lot.decision == "Accept"
	lot.db_set("status", "Accepted" if accepted else "Rejected")
	update_state(lot)
	if accepted:
		release_hold(lot.quality_hold, _("Lot {0} accepted").format(lot.name))
	elif lot.stage in ("Incoming", "Final") and lot.warehouse:
		if lot.quality_hold:
			reactivate_hold(lot.quality_hold, "Rejected Lot")
		else:
			name = create_hold(
				lot.item,
				lot.batch_no,
				lot.warehouse,
				"Rejected Lot",
				lot.lot_qty,
				"QMS Inspection Lot",
				lot.name,
			)
			lot.db_set("quality_hold", name)
	set_batch_status(lot.batch_no)
	if not accepted and setting_int("auto_ncr", 1) and not lot.nonconformance and not lot.reinspection_of:
		from quality_one.utils.nonconformance import create_from_lot

		lot.db_set("nonconformance", create_from_lot(lot))
	if lot.reinspection_of:
		from quality_one.utils.nonconformance import reinspection_done

		reinspection_done(lot)
	from quality_one.utils.spc_engine import add_lot

	add_lot(lot)
	from quality_one.utils.erpnext import update_reference_status

	update_reference_status(lot)


def on_cancel(lot) -> None:
	if lot.nonconformance and frappe.db.get_value("QMS Nonconformance", lot.nonconformance, "status") not in (
		"Cancelled",
		None,
	):
		frappe.throw(_("Cancel nonconformance {0} first.").format(lot.nonconformance))
	restore_state(lot)
	if lot.quality_hold:
		reactivate_hold(lot.quality_hold, "Pending Inspection")
		set_batch_status(lot.batch_no)
	lot.db_set("status", "Cancelled")
	from quality_one.utils.spc_engine import remove_lot

	remove_lot(lot)
	from quality_one.utils.erpnext import update_reference_status

	update_reference_status(lot)


def update_state(lot) -> None:
	plan = frappe.get_cached_doc("QMS Inspection Plan", lot.inspection_plan)
	if lot.sampling_method != "AQL" or plan.sampling_method != "AQL" or not plan.use_switching_rules:
		return
	state = get_state(plan.name, lot.item, lot.supplier, create=True)
	snapshot = {f: state.get(f) for f in STATE_FIELDS}
	snapshot["last_lot"] = state.last_lot
	accepted = lot.decision == "Accept"
	normal = class_plans(plan, lot.lot_qty, "Normal")["classes"]
	counts = {"Major": cint(lot.major_defectives), "Minor": cint(lot.minor_defectives)}
	tighter_ok = True
	for cls, aql in (("Major", plan.aql_major), ("Minor", plan.aql_minor)):
		if cls in normal and aql and normal[cls]["letter"]:
			if counts[cls] > sampling.tighter_acceptance(normal[cls]["letter"], aql):
				tighter_ok = False
	main = class_limits(lot).get("Major") or class_limits(lot).get("Minor") or {"ac": 0}
	current = {
		"severity": state.severity,
		"consecutive_accepted": cint(state.consecutive_accepted),
		"switching_score": cint(state.switching_score),
		"rejected_on_tightened": cint(state.rejected_on_tightened),
		"recent": state.recent_results or "",
	}
	new, note = sampling.next_state(
		current,
		accepted,
		ac=main["ac"],
		accepted_one_step_tighter=accepted and tighter_ok,
		allow_reduced=bool(setting_int("allow_reduced_inspection")),
		discontinue_after=setting_int("discontinue_after", 5),
	)
	state.severity = new["severity"]
	state.consecutive_accepted = new["consecutive_accepted"]
	state.switching_score = new["switching_score"]
	state.rejected_on_tightened = new["rejected_on_tightened"]
	state.recent_results = new["recent"]
	state.last_lot = lot.name
	if note:
		state.last_change = today()
		state.log = ((state.log or "") + f"\n{today()} {lot.name}: {note}").strip()[-4000:]
	state.flags.ignore_permissions = True
	state.save()
	lot.db_set(
		{
			"sampling_state": state.name,
			"state_snapshot": json.dumps(snapshot),
			"switch_note": note or lot.switch_note,
		}
	)
	if note and new["severity"] == "Discontinued" and lot.supplier:
		from quality_one.utils.suppliers import discontinue_supplier

		discontinue_supplier(lot, note)


def restore_state(lot) -> None:
	if not lot.sampling_state or not lot.state_snapshot:
		return
	state = frappe.get_doc("QMS Sampling State", lot.sampling_state)
	if state.last_lot != lot.name:
		frappe.msgprint(
			_("Later lots have been judged since, so the switching state {0} was left as it is.").format(
				state.name
			),
			alert=True,
		)
		return
	snapshot = json.loads(lot.state_snapshot)
	for field in STATE_FIELDS:
		state.set(field, snapshot.get(field))
	state.last_lot = snapshot.get("last_lot")
	state.log = ((state.log or "") + f"\n{today()} {lot.name}: cancelled, state restored").strip()[-4000:]
	state.flags.ignore_permissions = True
	state.save()


# ----------------------------------------------------------------------------- the inspection station


def sheet(lot_name: str) -> dict:
	"""Everything the inspection station needs to show a lot as a grid of units x characteristics."""
	from quality_one.utils.plans import spec_text

	lot = frappe.get_doc("QMS Inspection Lot", lot_name)
	lot.check_permission("read")
	readings = {}
	for r in lot.readings:
		readings[f"{r.sample_no}|{r.characteristic}"] = {
			"value": r.value,
			"result": r.result,
			"defect_code": r.defect_code,
			"gauge": r.gauge,
			"note": r.note,
		}
	return {
		"lot": {
			"name": lot.name,
			"item": lot.item,
			"item_name": lot.item_name,
			"batch_no": lot.batch_no,
			"stage": lot.stage,
			"status": lot.status,
			"docstatus": lot.docstatus,
			"lot_qty": lot.lot_qty,
			"uom": lot.uom,
			"supplier": lot.supplier,
			"sample_size": lot.sample_size,
			"severity": lot.severity,
			"code_letter": lot.code_letter,
			"sampling_method": lot.sampling_method,
			"decision": lot.decision,
			"decision_reason": lot.decision_reason,
			"critical_defectives": lot.critical_defectives,
			"major_defectives": lot.major_defectives,
			"minor_defectives": lot.minor_defectives,
			"classes": class_limits(lot),
			"can_write": lot.has_permission("write") and lot.docstatus == 0,
		},
		"characteristics": [
			{
				"characteristic": r.characteristic,
				"type": r.characteristic_type,
				"defect_class": r.defect_class,
				"sample_size": r.sample_size,
				"sampling": r.sampling,
				"has_lsl": r.has_lsl,
				"lsl": r.lsl,
				"has_usl": r.has_usl,
				"usl": r.usl,
				"nominal": r.nominal,
				"uom": r.uom,
				"spec": spec_text(r),
				"gauge": r.gauge,
				"result": r.result,
				"measured": r.measured,
				"nonconforming": r.nonconforming,
				"mean": r.mean,
				"instructions": r.instructions,
			}
			for r in lot.results
		],
		"readings": readings,
	}


def save_readings(lot_name: str, readings: list, gauges: dict | None = None, submit: bool = False) -> dict:
	"""Replace the readings of a lot with those from the station grid and judge it again."""
	lot = frappe.get_doc("QMS Inspection Lot", lot_name)
	lot.check_permission("write")
	if lot.docstatus != 0:
		frappe.throw(_("Lot {0} has already been decided.").format(lot.name))
	lot.set("readings", [])
	for r in sorted(readings, key=lambda x: (cint(x.get("sample_no")), x.get("characteristic") or "")):
		value = r.get("value")
		result = r.get("result") or ""
		if (value in (None, "") or value != value) and not result:
			continue
		lot.append(
			"readings",
			{
				"sample_no": cint(r.get("sample_no")),
				"characteristic": r.get("characteristic"),
				"value": flt(value) if value not in (None, "") else 0,
				"result": result,
				"defect_code": r.get("defect_code"),
				"gauge": r.get("gauge") or (gauges or {}).get(r.get("characteristic")),
				"note": r.get("note"),
			},
		)
	for res in lot.results:
		if gauges and gauges.get(res.characteristic):
			res.gauge = gauges[res.characteristic]
	if not lot.inspector:
		lot.inspector = frappe.session.user
	if not lot.inspection_date:
		lot.inspection_date = today()
	lot.save()
	if submit:
		lot.submit()
	return sheet(lot.name)
