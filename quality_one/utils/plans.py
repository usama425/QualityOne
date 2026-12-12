"""Inspection plans: which plan applies to a lot, and the sampling plan of each defect class."""

from math import ceil

import frappe
from frappe import _
from frappe.utils import cint, flt

from quality_one.utils import sampling
from quality_one.utils.calculations import limits_of

CLASSES = ("Critical", "Major", "Minor")


def find_plan(item: str, stage: str, supplier: str | None = None, operation: str | None = None) -> str | None:
	"""The active plan for an item at a stage. A plan for the supplier (or the operation) wins over a
	general one; plans for another supplier or operation never apply."""
	best, best_score = None, -1
	for row in frappe.get_all(
		"QMS Inspection Plan",
		filters={"item": item, "stage": stage, "is_active": 1},
		fields=["name", "supplier", "operation"],
		order_by="modified desc",
	):
		if row.supplier and row.supplier != supplier:
			continue
		if row.operation and row.operation != operation:
			continue
		score = (2 if row.supplier else 0) + (1 if row.operation else 0)
		if score > best_score:
			best, best_score = row.name, score
	return best


def lot_units(lot_qty) -> int:
	"""Sampling counts whole units; a lot of 12.5 kg counts as 13."""
	return max(1, ceil(flt(lot_qty) - 1e-9))


def lot_plan_classes(plan) -> list[str]:
	"""Defect classes of the characteristics judged on the lot's sample (not the fixed checks)."""
	found = {row.defect_class for row in plan.characteristics if (row.sampling or "Lot Plan") == "Lot Plan"}
	return [c for c in CLASSES if c in found]


def class_plans(plan, lot_qty, severity: str = "Normal") -> dict:
	"""{"letter", "sample_size", "classes": {class: {"n", "ac", "re"}}} for a lot.

	AQL plans use ISO 2859-1 per class; critical defects take the largest sample with zero acceptance.
	"""
	units = lot_units(lot_qty)
	classes = lot_plan_classes(plan)
	out = {"letter": "", "sample_size": 0, "classes": {}}
	method = plan.sampling_method or "AQL"
	if method == "AQL":
		letter = sampling.code_letter(units, plan.inspection_level or "II")
		out["letter"] = letter
		for cls, aql in (("Major", plan.aql_major), ("Minor", plan.aql_minor)):
			if cls in classes:
				if not aql:
					frappe.throw(_("Set the AQL for {0} defects on plan {1}.").format(_(cls), plan.name))
				p = sampling.plan(units, plan.inspection_level or "II", aql, severity)
				out["classes"][cls] = {
					"n": p["sample_size"],
					"ac": p["ac"],
					"re": p["re"],
					"letter": p["letter"],
				}
		if "Critical" in classes:
			n = max([c["n"] for c in out["classes"].values()] or [0])
			if not n:
				n = min(sampling.SAMPLE_SIZES[sampling.LETTERS.index(letter)], units)
			out["classes"]["Critical"] = {"n": n, "ac": 0, "re": 1, "letter": ""}
	else:
		if method == "Fixed Sample":
			n = sampling.fixed_plan(units, cint(plan.fixed_sample_size) or 1)["sample_size"]
		elif method == "Percentage":
			n = sampling.percentage_plan(units, flt(plan.sample_percent))["sample_size"]
		else:
			n = units
		ac = 0 if method == "100% Inspection" else cint(plan.acceptance_number)
		for cls in classes:
			cls_ac = 0 if cls == "Critical" else ac
			out["classes"][cls] = {"n": n, "ac": cls_ac, "re": cls_ac + 1, "letter": ""}
	fixed = [cint(r.sample_size) for r in plan.characteristics if r.sampling == "Fixed"]
	out["sample_size"] = max([c["n"] for c in out["classes"].values()] + [min(f, units) for f in fixed] + [0])
	return out


def characteristic_sample(plan_row, classes: dict, units: int) -> int:
	if plan_row.sampling == "Fixed":
		return max(1, min(cint(plan_row.sample_size) or 1, units))
	return classes.get(plan_row.defect_class, {}).get("n", 0)


def preview(plan_name: str, lot_qty: float) -> dict:
	"""Plans for a lot size under each severity, with the OC curve of the major (or first) class."""
	plan = frappe.get_doc("QMS Inspection Plan", plan_name)
	units = lot_units(lot_qty)
	out = {"lot_qty": units, "severities": {}, "oc": [], "aoql": None}
	severities = ("Normal", "Tightened", "Reduced") if plan.sampling_method == "AQL" else ("Normal",)
	for severity in severities:
		out["severities"][severity] = class_plans(plan, units, severity)
	normal = out["severities"]["Normal"]["classes"]
	main = normal.get("Major") or normal.get("Minor") or normal.get("Critical")
	if main:
		out["oc"] = sampling.oc_curve(main["n"], main["ac"])
		out["aoql"] = sampling.aoql(main["n"], main["ac"], units)
		out["producer_point"] = sampling.quality_at(main["n"], main["ac"], 0.95)
		out["consumer_point"] = sampling.quality_at(main["n"], main["ac"], 0.10)
		out["oc_class"] = "Major" if normal.get("Major") else ("Minor" if normal.get("Minor") else "Critical")
	return out


def spec_text(row) -> str:
	"""'10.000 (9.950 to 10.050) mm' or 'Pass / Fail'."""
	if row.characteristic_type == "Attribute":
		return _("Pass / Fail")
	lsl, usl = limits_of(row)
	parts = []
	if row.nominal:
		parts.append(f"{flt(row.nominal):g}")
	if lsl is not None and usl is not None:
		parts.append(f"({lsl:g} – {usl:g})")
	elif lsl is not None:
		parts.append(f"≥ {lsl:g}")
	elif usl is not None:
		parts.append(f"≤ {usl:g}")
	if row.uom:
		parts.append(row.uom)
	return " ".join(parts)
