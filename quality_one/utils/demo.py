"""Demo data: ten weeks of incoming inspection, SPC, a rejected lot with its NCR, MRB, CAPA and SCAR, a
customer complaint, an FMEA, gauge calibrations (one out of tolerance) and a gauge R&R study.

Everything goes through the real code (lots, switching rules, holds, SPC, NCRs) with
frappe.flags.quality_one_today set to each simulated day. No stock is moved, so the demo works on any
ERPNext site that has a company."""

import random

import frappe
from frappe import _
from frappe.utils import add_days, getdate, nowdate

from quality_one.utils.settings import clear_cache

SHAFT, BRACKET = "QO-SHAFT-20", "QO-BRACKET-A"
SUPPLIER, CUSTOMER = "QO Demo Steel Co", "QO Demo Motors"


def load() -> str:
	if frappe.db.exists("Item", SHAFT):
		return _("The demo data is already there.")
	company = frappe.defaults.get_global_default("company") or frappe.db.get_value("Company", {})
	if not company:
		frappe.throw(_("Create a company first."))
	rng = random.Random(20)
	start = add_days(getdate(nowdate()), -70)
	frappe.flags.quality_one_links = {}
	try:
		frappe.flags.quality_one_today = add_days(start, -30)
		masters(company)
		gauges(add_days(start, -30))
		plans()
		lots = incoming_lots(start, rng, company)
		frappe.flags.quality_one_today = getdate(nowdate())
		follow_up(lots, rng)
	finally:
		frappe.flags.quality_one_today = None
		frappe.flags.quality_one_links = None
		clear_cache()
	return _(
		"Demo data created: {0} inspection lots, SPC chart, NCRs, CAPA, SCAR, complaint, FMEA, gauges and calibrations."
	).format(len(lots))


def first(doctype: str, filters: dict | None = None, fallback: str | None = None) -> str | None:
	return frappe.db.get_value(doctype, filters or {}, "name") or fallback


def masters(company: str) -> None:
	group = first("Item Group", {"is_group": 0}) or "All Item Groups"
	for code, name, batch in ((SHAFT, "Drive shaft 20 mm", 1), (BRACKET, "Mounting bracket A", 0)):
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": code,
				"item_name": name,
				"item_group": group,
				"stock_uom": "Nos",
				"is_stock_item": 1,
				"has_batch_no": batch,
				"qms_requires_approved_supplier": 1,
			}
		).insert(ignore_permissions=True)
	if not frappe.db.exists("Supplier", SUPPLIER):
		frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": SUPPLIER,
				"supplier_group": first("Supplier Group", {"is_group": 0}) or "All Supplier Groups",
				"email_id": "quality@steel.example.com",
			}
		).insert(ignore_permissions=True)
	if not frappe.db.exists("Customer", CUSTOMER):
		frappe.get_doc(
			{
				"doctype": "Customer",
				"customer_name": CUSTOMER,
				"customer_group": first("Customer Group", {"is_group": 0}) or "All Customer Groups",
				"territory": first("Territory", {"is_group": 0}) or "All Territories",
				"email_id": "buyer@motors.example.com",
			}
		).insert(ignore_permissions=True)
	frappe.get_doc(
		{
			"doctype": "QMS Approved Supplier",
			"supplier": SUPPLIER,
			"item": SHAFT,
			"status": "Approved",
			"approved_on": frappe.flags.quality_one_today,
		}
	).insert(ignore_permissions=True)


def gauges(day) -> None:
	for gid, name, kind, points, tol in (
		("QO-MIC-01", "Outside micrometer 0-25 mm", "Micrometer", "5\n10\n20", 0.002),
		("QO-CAL-01", "Digital caliper 0-150 mm", "Caliper", "25\n100\n150", 0.02),
		("QO-GNG-01", "M8 thread plug gauge", "Thread Gauge", "", 0),
	):
		frappe.get_doc(
			{
				"doctype": "QMS Gauge",
				"gauge_id": gid,
				"gauge_name": name,
				"gauge_type": kind,
				"calibration_interval_days": 365,
				"reference_points": points,
				"tolerance": tol,
				"location": "QC lab",
				"custodian": frappe.session.user if frappe.session.user != "Guest" else None,
			}
		).insert(ignore_permissions=True)
		refs = [float(p) for p in points.split()] or [1.0]
		cal = frappe.get_doc(
			{
				"doctype": "QMS Calibration",
				"gauge": gid,
				"calibration_date": day,
				"standard_used": "Gauge block set GB-112",
				"traceability": "National standard, certificate NS-2026-114",
				"temperature": 20.1,
				"humidity": 45,
				"points": [
					{
						"reference_value": r,
						"tolerance": tol or 0.001,
						"as_found": r + (tol or 0.001) / 4,
						"uncertainty": (tol or 0.001) / 5,
					}
					for r in refs
				],
			}
		)
		cal.insert(ignore_permissions=True)
		cal.submit()


def characteristic_rows():
	return [
		{
			"characteristic": "Outer Diameter",
			"defect_class": "Major",
			"nominal": 20.0,
			"has_lsl": 1,
			"lsl": 19.97,
			"has_usl": 1,
			"usl": 20.03,
			"spc": 1,
		},
		{
			"characteristic": "Length",
			"defect_class": "Major",
			"nominal": 100.0,
			"has_lsl": 1,
			"lsl": 99.8,
			"has_usl": 1,
			"usl": 100.2,
		},
		{"characteristic": "Surface Finish", "defect_class": "Minor"},
		{"characteristic": "Thread Fit", "defect_class": "Critical"},
	]


def plans() -> None:
	frappe.get_doc(
		{
			"doctype": "QMS Inspection Plan",
			"plan_name": "Shaft incoming",
			"item": SHAFT,
			"stage": "Incoming",
			"sampling_method": "AQL",
			"inspection_level": "II",
			"aql_major": "1.0",
			"aql_minor": "2.5",
			"hold_until_accepted": 1,
			"characteristics": characteristic_rows(),
		}
	).insert(ignore_permissions=True)
	frappe.get_doc(
		{
			"doctype": "QMS Inspection Plan",
			"plan_name": "Bracket final",
			"item": BRACKET,
			"stage": "Final",
			"sampling_method": "Fixed Sample",
			"fixed_sample_size": 8,
			"characteristics": [
				{
					"characteristic": "Length",
					"defect_class": "Major",
					"nominal": 60.0,
					"has_lsl": 1,
					"lsl": 59.9,
					"has_usl": 1,
					"usl": 60.1,
				},
				{"characteristic": "Label and Packaging", "defect_class": "Minor"},
			],
		}
	).insert(ignore_permissions=True)
	frappe.get_doc(
		{
			"doctype": "QMS SPC Chart",
			"chart_name": "Shaft OD (incoming)",
			"item": SHAFT,
			"characteristic": "Outer Diameter",
			"chart_type": "Xbar-R",
			"subgroup_size": 5,
			"stage": "Incoming",
			"raise_ncr": 0,
		}
	).insert(ignore_permissions=True)


def incoming_lots(start, rng, company) -> list:
	from quality_one.utils.inspection import create_lot, save_readings

	warehouse = first("Warehouse", {"company": company, "is_group": 0})
	gauge = {"Outer Diameter": "QO-MIC-01", "Length": "QO-CAL-01", "Thread Fit": "QO-GNG-01"}
	made = []
	# weeks 4 and 6 have problems: a drifting diameter and scratched surfaces
	for week in range(10):
		for half in (0, 3):
			day = add_days(start, week * 7 + half)
			frappe.flags.quality_one_today = day
			batch = frappe.get_doc(
				{"doctype": "Batch", "item": SHAFT, "batch_id": f"QO-SH-{len(made) + 1:04d}"}
			)
			batch.insert(ignore_permissions=True)
			lot = create_lot(
				SHAFT,
				"Incoming",
				rng.choice([500, 800, 1000, 1200]),
				supplier=SUPPLIER,
				batch_no=batch.name,
				warehouse=warehouse,
			)
			drift = 0.022 if week == 4 else 0.0
			scratches = 3 if week == 6 and half == 0 else 0
			readings = []
			for res in lot.results:
				for unit in range(1, res.sample_size + 1):
					row = {"sample_no": unit, "characteristic": res.characteristic}
					if res.characteristic == "Outer Diameter":
						row["value"] = round(rng.gauss(20.0 + drift, 0.006), 4)
					elif res.characteristic == "Length":
						row["value"] = round(rng.gauss(100.0, 0.05), 3)
					elif res.characteristic == "Surface Finish":
						row["result"] = "Fail" if unit <= scratches else "Pass"
						if row["result"] == "Fail":
							row["defect_code"] = "VIS-SCR"
					else:
						row["result"] = "Pass"
					readings.append(row)
			save_readings(lot.name, readings, gauge, submit=True)
			made.append(lot.name)
	return made


def follow_up(lots, rng) -> None:
	from quality_one.utils import suppliers
	from quality_one.utils.calibration import refresh_all

	rejected = frappe.get_all(
		"QMS Inspection Lot",
		filters={"name": ["in", lots], "status": "Rejected"},
		pluck="nonconformance",
		order_by="creation",
	)
	ncr_name = next((n for n in rejected if n), None)
	if ncr_name:
		ncr = frappe.get_doc("QMS Nonconformance", ncr_name)
		ncr.containment = "Batch quarantined; stock in transit stopped at the supplier."
		ncr.containment_done = 1
		ncr.labour_cost = 180
		ncr.append(
			"dispositions",
			{
				"disposition": "Sort and Reinspect",
				"qty": ncr.qty_nonconforming,
				"note": "100% sort by the supplier on site",
			},
		)
		ncr.save()
		ncr.approve_dispositions("Supplier sorts at our site at their cost")
		ncr.reload()
		ncr.execute_disposition(ncr.dispositions[0].name)
		ncr.reload()
		capa_name = ncr.make_capa()
		capa = frappe.get_doc("QMS CAPA", capa_name)
		capa.update(
			{
				"what_happened": "Shaft diameters above the upper limit in two lots",
				"where_found": "Incoming inspection",
				"how_detected": "AQL sampling with micrometer QO-MIC-01",
				"how_many": f"{ncr.qty_nonconforming:g} pieces suspect",
				"containment": "Lots on hold, supplier sorting",
				"containment_verified": 1,
				"root_cause": "The grinding wheel dresser at the supplier was worn and nobody checked the first piece after a wheel change.",
				"escape_point": "The supplier's final check used a caliper that cannot resolve 0.01 mm.",
				"prevention": "First-piece approval after every wheel change, micrometer at final inspection.",
			}
		)
		capa.append(
			"whys",
			{
				"question": "Why were diameters oversize?",
				"answer": "The grinding wheel was not dressed correctly.",
			},
		)
		capa.append(
			"whys",
			{"question": "Why was it not dressed correctly?", "answer": "The dresser diamond was worn."},
		)
		capa.append(
			"whys", {"question": "Why was a worn diamond used?", "answer": "No replacement interval was set."}
		)
		capa.append(
			"causes",
			{"category": "Machine", "cause": "Worn dresser diamond", "verified": 1, "is_root_cause": 1},
		)
		capa.append(
			"causes",
			{"category": "Measurement", "cause": "Caliper used for a 0.06 mm tolerance", "verified": 1},
		)
		capa.append("causes", {"category": "Method", "cause": "No first-piece check after wheel change"})
		capa.append(
			"actions",
			{
				"action_type": "Corrective",
				"description": "Replace dresser diamond and set a 200-hour interval",
				"owner_user": capa.owner_user,
				"due_date": add_days(nowdate(), -5),
				"status": "Done",
			},
		)
		capa.append(
			"actions",
			{
				"action_type": "Preventive",
				"description": "Add first-piece approval to the supplier control plan",
				"owner_user": capa.owner_user,
				"due_date": add_days(nowdate(), 10),
			},
		)
		capa.save()
		scar = frappe.get_doc("QMS Supplier Corrective Action", ncr.make_scar())
		if not scar.contact_email:
			scar.db_set("contact_email", "quality@steel.example.com")
		scar.send()
		token = frappe.flags.quality_one_links.get(scar.name)
		if token:
			suppliers.respond(
				token,
				{
					"containment_response": "All stock at our site and in transit sorted with micrometers; 14 pieces rejected.",
					"root_cause_response": "Worn dresser diamond on grinder G3.",
					"corrective_action_response": "Diamond replaced, replacement interval of 200 hours.",
					"preventive_action_response": "First-piece approval with micrometer after every wheel change.",
					"implementation_date": nowdate(),
					"responder_name": "R. Patel, Quality Manager",
				},
			)
	complaint = frappe.get_doc(
		{
			"doctype": "QMS Customer Complaint",
			"customer": CUSTOMER,
			"customer_reference": "MOT-QC-0441",
			"received_on": add_days(nowdate(), -3),
			"severity": "Major",
			"item": SHAFT,
			"qty_affected": 6,
			"description": "<p>Six shafts would not go into the bearing seat on line 2.</p>",
		}
	)
	complaint.insert(ignore_permissions=True)
	complaint.start_investigation()
	frappe.get_doc(
		{
			"doctype": "QMS FMEA",
			"title": "Shaft receiving and machining",
			"item": SHAFT,
			"process_name": "Receiving, turning, grinding",
			"status": "Active",
			"rows": [
				{
					"process_step": "Receiving",
					"failure_mode": "Oversize diameter accepted",
					"effect": "Shaft will not fit the bearing",
					"severity": 8,
					"cause": "Sampling misses a drifting process",
					"occurrence": 4,
					"detection_controls": "AQL micrometer check",
					"detection": 5,
					"recommended_action": "SPC on supplier data",
				},
				{
					"process_step": "Turning",
					"failure_mode": "Length out of tolerance",
					"effect": "Assembly gap",
					"severity": 5,
					"cause": "Tool wear",
					"occurrence": 3,
					"detection_controls": "Caliper every 25 pieces",
					"detection": 3,
				},
				{
					"process_step": "Grinding",
					"failure_mode": "Burn marks",
					"effect": "Early fatigue failure",
					"severity": 9,
					"cause": "Coolant flow low",
					"occurrence": 2,
					"detection_controls": "Visual",
					"detection": 6,
					"recommended_action": "Coolant flow switch",
				},
				{
					"process_step": "Packing",
					"failure_mode": "Corrosion in transit",
					"effect": "Customer rejects",
					"severity": 6,
					"cause": "No VCI paper",
					"occurrence": 2,
					"detection_controls": "None",
					"detection": 8,
				},
			],
		}
	).insert(ignore_permissions=True)
	study = frappe.get_doc(
		{
			"doctype": "QMS Gauge Study",
			"gauge": "QO-MIC-01",
			"characteristic": "Outer Diameter",
			"operators": 3,
			"parts": 10,
			"trials": 3,
			"tolerance": 0.06,
		}
	)
	parts = [20.0 + rng.uniform(-0.025, 0.025) for _p in range(10)]
	bias = {"A": 0.0, "B": 0.0015, "C": -0.001}
	for trial in (1, 2, 3):
		for op in "ABC":
			for i, size in enumerate(parts, start=1):
				study.append(
					"readings",
					{
						"operator": op,
						"part": i,
						"trial": trial,
						"value": round(size + bias[op] + rng.gauss(0, 0.0012), 4),
					},
				)
	study.insert(ignore_permissions=True)
	cal = frappe.get_doc(
		{
			"doctype": "QMS Calibration",
			"gauge": "QO-CAL-01",
			"calibration_date": nowdate(),
			"standard_used": "Gauge block set GB-112",
			"points": [
				{"reference_value": 25, "tolerance": 0.02, "as_found": 25.01},
				{
					"reference_value": 100,
					"tolerance": 0.02,
					"as_found": 100.035,
					"adjusted": 1,
					"as_left": 100.005,
				},
				{
					"reference_value": 150,
					"tolerance": 0.02,
					"as_found": 150.03,
					"adjusted": 1,
					"as_left": 150.01,
				},
			],
		}
	)
	cal.insert(ignore_permissions=True)
	cal.submit()
	refresh_all()
	for months_back in (2, 1, 0):
		suppliers.build_scorecards(add_days(getdate(nowdate()).replace(day=1), -28 * months_back))
