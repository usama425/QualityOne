"""Integration tests for QualityOne (need a site with ERPNext):
bench --site <site> run-tests --app quality_one --module quality_one.tests.test_quality_one"""

import frappe
from frappe.utils import add_days, nowdate

try:
	from frappe.tests import IntegrationTestCase
except ImportError:  # Frappe v14
	from frappe.tests.utils import FrappeTestCase as IntegrationTestCase

from quality_one.utils import erpnext, inspection, nonconformance, spc_engine, suppliers
from quality_one.utils.holds import check_stock_doc
from quality_one.utils.settings import clear_cache

ITEM = "_QO Test Shaft"
SUPPLIER = "_QO Test Supplier"


def company() -> str:
	return frappe.defaults.get_global_default("company") or frappe.db.get_value("Company", {})


def warehouse() -> str:
	return frappe.db.get_value("Warehouse", {"company": company(), "is_group": 0})


def ensure_masters():
	if not frappe.db.exists("Item", ITEM):
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": ITEM,
				"item_name": "Test shaft",
				"item_group": frappe.db.get_value("Item Group", {"is_group": 0}) or "All Item Groups",
				"stock_uom": "Nos",
				"is_stock_item": 1,
			}
		).insert(ignore_permissions=True)
	if not frappe.db.exists("Supplier", SUPPLIER):
		frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": SUPPLIER,
				"supplier_group": frappe.db.get_value("Supplier Group", {"is_group": 0})
				or "All Supplier Groups",
			}
		).insert(ignore_permissions=True)
	if not frappe.db.exists("QMS Gauge", "_QO-MIC"):
		frappe.get_doc(
			{
				"doctype": "QMS Gauge",
				"gauge_id": "_QO-MIC",
				"gauge_name": "Test micrometer",
				"gauge_type": "Micrometer",
				"calibration_interval_days": 365,
				"tolerance": 0.002,
				"reference_points": "10\n20",
			}
		).insert(ignore_permissions=True)


def make_plan(name="_QO Incoming", **kw):
	if frappe.db.exists("QMS Inspection Plan", name):
		frappe.delete_doc("QMS Inspection Plan", name, force=True)
	for other in frappe.get_all(
		"QMS Inspection Plan", filters={"item": ITEM, "stage": kw.get("stage", "Incoming")}, pluck="name"
	):
		frappe.db.set_value("QMS Inspection Plan", other, "is_active", 0)
	doc = {
		"doctype": "QMS Inspection Plan",
		"plan_name": name,
		"item": ITEM,
		"stage": "Incoming",
		"sampling_method": "AQL",
		"inspection_level": "II",
		"aql_major": "1.0",
		"aql_minor": "2.5",
		"hold_until_accepted": 1,
		"characteristics": [
			{
				"characteristic": "Outer Diameter",
				"defect_class": "Major",
				"nominal": 20,
				"has_lsl": 1,
				"lsl": 19.97,
				"has_usl": 1,
				"usl": 20.03,
				"spc": 1,
			},
			{"characteristic": "Surface Finish", "defect_class": "Minor"},
		],
	}
	doc.update(kw)
	return frappe.get_doc(doc).insert(ignore_permissions=True)


def readings_for(lot, bad_units=(), value=20.0):
	rows = []
	for res in lot.results:
		for unit in range(1, res.sample_size + 1):
			if res.characteristic == "Outer Diameter":
				rows.append(
					{
						"sample_no": unit,
						"characteristic": res.characteristic,
						"value": 20.05 if unit in bad_units else value,
					}
				)
			else:
				rows.append({"sample_no": unit, "characteristic": res.characteristic, "result": "Pass"})
	return rows


class QualityOneTestCase(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		clear_cache()
		ensure_masters()
		self.plan = make_plan()
		self.addCleanup(clear_cache)

	def lot(self, qty=1000, **kw):
		return inspection.create_lot(ITEM, "Incoming", qty, supplier=SUPPLIER, warehouse=warehouse(), **kw)


class TestInspectionLots(QualityOneTestCase):
	def test_iso_plan_per_class(self):
		lot = self.lot(1000)
		self.assertEqual(lot.code_letter, "J")
		self.assertEqual((lot.major_n, lot.major_ac, lot.major_re), (80, 2, 3))
		self.assertEqual((lot.minor_n, lot.minor_ac), (80, 5))
		self.assertEqual(lot.sample_size, 80)
		self.assertEqual(len(lot.results), 2)

	def test_accepting_releases_the_hold(self):
		lot = self.lot(500)
		self.assertTrue(lot.quality_hold)
		self.assertEqual(frappe.db.get_value("QMS Quality Hold", lot.quality_hold, "status"), "Active")
		inspection.save_readings(lot.name, readings_for(lot), submit=True)
		lot.reload()
		self.assertEqual(lot.status, "Accepted")
		self.assertEqual(frappe.db.get_value("QMS Quality Hold", lot.quality_hold, "status"), "Released")

	def test_acceptance_needs_every_reading(self):
		lot = self.lot(500)
		rows = readings_for(lot)[:10]
		with self.assertRaises(frappe.ValidationError):
			inspection.save_readings(lot.name, rows, submit=True)

	def test_early_rejection_raises_an_ncr_and_keeps_stock_held(self):
		lot = self.lot(1000)
		inspection.save_readings(
			lot.name,
			[{"sample_no": u, "characteristic": "Outer Diameter", "value": 20.06} for u in (1, 2, 3)],
			submit=True,
		)
		lot.reload()
		self.assertEqual(lot.status, "Rejected")
		self.assertTrue(lot.nonconformance)
		hold = frappe.get_doc("QMS Quality Hold", lot.quality_hold)
		self.assertEqual((hold.status, hold.reason), ("Active", "Rejected Lot"))
		ncr = frappe.get_doc("QMS Nonconformance", lot.nonconformance)
		self.assertEqual(ncr.source, "Incoming Inspection")
		self.assertEqual(ncr.qty_nonconforming, 1000)

	def test_two_rejections_switch_to_tightened(self):
		for _i in range(2):
			lot = self.lot(1000)
			inspection.save_readings(
				lot.name,
				[{"sample_no": u, "characteristic": "Outer Diameter", "value": 20.06} for u in (1, 2, 3)],
				submit=True,
			)
			ncr = frappe.get_doc(
				"QMS Nonconformance", frappe.db.get_value("QMS Inspection Lot", lot.name, "nonconformance")
			)
			ncr.cancel_ncr("test")
		state = inspection.get_state(self.plan.name, ITEM, SUPPLIER)
		self.assertEqual(state.severity, "Tightened")
		nxt = self.lot(1000)
		self.assertEqual(nxt.severity, "Tightened")
		self.assertEqual(nxt.major_ac, 1)

	def test_overdue_gauge_is_refused(self):
		before = frappe.db.get_value("QMS Gauge", "_QO-MIC", ["calibration_status", "next_due"], as_dict=True)
		frappe.db.set_value(
			"QMS Gauge", "_QO-MIC", {"calibration_status": "Overdue", "next_due": add_days(nowdate(), -1)}
		)
		frappe.clear_document_cache("QMS Gauge", "_QO-MIC")
		self.addCleanup(frappe.clear_document_cache, "QMS Gauge", "_QO-MIC")
		self.addCleanup(frappe.db.set_value, "QMS Gauge", "_QO-MIC", before)
		lot = self.lot(50)
		with self.assertRaises(frappe.ValidationError):
			inspection.save_readings(lot.name, readings_for(lot)[:2], gauges={"Outer Diameter": "_QO-MIC"})


class TestHoldsAndDispositions(QualityOneTestCase):
	def test_held_stock_cannot_be_issued(self):
		lot = self.lot(100)
		se = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"purpose": "Material Issue",
				"stock_entry_type": "Material Issue",
				"company": company(),
				"items": [
					{
						"item_code": ITEM,
						"qty": 1,
						"uom": "Nos",
						"conversion_factor": 1,
						"s_warehouse": lot.warehouse,
					}
				],
			}
		)
		with self.assertRaises(frappe.ValidationError):
			check_stock_doc(se)
		se.qms_nonconformance = "anything"  # disposition entries made by QualityOne may move it
		check_stock_doc(se)

	def test_mrb_approval_and_closing(self):
		lot = self.lot(100)
		bad = [{"sample_no": u, "characteristic": "Outer Diameter", "value": 20.06} for u in (1, 2, 3)]
		inspection.save_readings(lot.name, bad, submit=True)
		ncr = frappe.get_doc(
			"QMS Nonconformance", frappe.db.get_value("QMS Inspection Lot", lot.name, "nonconformance")
		)
		ncr.append("dispositions", {"disposition": "Use As Is", "qty": ncr.qty_nonconforming})
		ncr.save()
		self.assertTrue(ncr.mrb_required)
		with self.assertRaises(frappe.ValidationError):
			nonconformance.execute(ncr, ncr.dispositions[0].name)
		ncr.approve_dispositions("deviation granted")
		ncr.reload()
		nonconformance.execute(ncr, ncr.dispositions[0].name)
		ncr.reload()
		self.assertEqual(ncr.dispositions[0].status, "Done")
		ncr.capa_required = 0
		ncr.save()
		nonconformance.close(ncr, "ok")
		self.assertEqual(frappe.db.get_value("QMS Quality Hold", lot.quality_hold, "status"), "Released")

	def test_dispositions_cannot_exceed_the_quantity(self):
		ncr = frappe.get_doc(
			{
				"doctype": "QMS Nonconformance",
				"source": "Internal",
				"item": ITEM,
				"qty_nonconforming": 5,
				"description": "x",
			}
		).insert()
		ncr.append("dispositions", {"disposition": "Scrap", "qty": 6})
		with self.assertRaises(frappe.ValidationError):
			ncr.save()


class TestSPC(QualityOneTestCase):
	def test_point_beyond_limits_signals(self):
		name = "_QO OD chart"
		if frappe.db.exists("QMS SPC Chart", name):
			frappe.delete_doc("QMS SPC Chart", name, force=True)
		chart = frappe.get_doc(
			{
				"doctype": "QMS SPC Chart",
				"chart_name": name,
				"item": ITEM,
				"characteristic": "Outer Diameter",
				"chart_type": "I-MR",
			}
		).insert()
		self.assertTrue(chart.has_lsl and chart.has_usl)  # copied from the plan
		for i, v in enumerate([20.0, 20.002, 19.998, 20.001, 19.999, 20.0, 20.002, 19.999, 20.001, 20.0]):
			frappe.get_doc(
				{
					"doctype": "QMS SPC Subgroup",
					"chart": name,
					"subgroup_time": f"2026-01-{i + 1:02d} 08:00:00",
					"readings": str(v),
				}
			).insert()
		chart.reload()
		chart.limits_frozen = 1
		chart.save()
		frappe.get_doc(
			{
				"doctype": "QMS SPC Subgroup",
				"chart": name,
				"subgroup_time": "2026-01-20 08:00:00",
				"readings": "20.02",
			}
		).insert()
		signals = frappe.get_all("QMS SPC Signal", filters={"chart": name, "rule": 1}, pluck="name")
		self.assertTrue(signals)
		data = spc_engine.chart_data(name)
		self.assertEqual(len(data["points"]), 11)
		self.assertTrue(data["capability"]["cpk"])


class TestSuppliers(QualityOneTestCase):
	def test_scar_link_round_trip(self):
		frappe.flags.quality_one_links = {}
		self.addCleanup(setattr, frappe.flags, "quality_one_links", None)
		scar = frappe.get_doc(
			{
				"doctype": "QMS Supplier Corrective Action",
				"supplier": SUPPLIER,
				"contact_email": "supplier@test.example.com",
				"problem_description": "Oversize shafts",
			}
		).insert()
		scar.send()
		token = frappe.flags.quality_one_links[scar.name]
		self.assertFalse(suppliers.respond(token, {"responder_name": "X"})["ok"])
		answer = {
			"containment_response": "Sorted",
			"root_cause_response": "Worn tool",
			"corrective_action_response": "New tool",
			"responder_name": "Sam",
		}
		self.assertTrue(suppliers.respond(token, answer)["ok"])
		scar.reload()
		self.assertEqual(scar.status, "Responded")
		scar.review(0, "Add the preventive action")
		scar.reload()
		self.assertEqual(scar.response_round, 2)
		self.assertIsNone(suppliers.find_scar(token))

	def test_suspended_supplier_blocks_purchase_orders(self):
		frappe.db.delete("QMS Approved Supplier", {"supplier": SUPPLIER})
		frappe.get_doc(
			{"doctype": "QMS Approved Supplier", "supplier": SUPPLIER, "item": ITEM, "status": "Suspended"}
		).insert()
		po = frappe._dict(supplier=SUPPLIER, transaction_date=nowdate(), items=[frappe._dict(item_code=ITEM)])
		with self.assertRaises(frappe.ValidationError):
			erpnext.check_purchase_order(po)


class TestCalibration(QualityOneTestCase):
	def test_out_of_tolerance_finds_the_lots(self):
		first = frappe.get_doc(
			{
				"doctype": "QMS Calibration",
				"gauge": "_QO-MIC",
				"calibration_date": add_days(nowdate(), -30),
				"points": [{"reference_value": 10, "as_found": 10.0005}],
			}
		).insert()
		first.submit()
		lot = self.lot(50)
		inspection.save_readings(
			lot.name, readings_for(lot), gauges={"Outer Diameter": "_QO-MIC"}, submit=True
		)
		bad = frappe.get_doc(
			{
				"doctype": "QMS Calibration",
				"gauge": "_QO-MIC",
				"calibration_date": nowdate(),
				"points": [{"reference_value": 10, "as_found": 10.005, "adjusted": 1, "as_left": 10.0002}],
			}
		).insert()
		self.assertEqual((bad.as_found_result, bad.result), ("Fail", "Pass"))
		bad.submit()
		self.assertIn(lot.name, [i.inspection_lot for i in bad.impacts])
		self.assertTrue(bad.raise_impact_ncr())
		self.assertEqual(frappe.db.get_value("QMS Gauge", "_QO-MIC", "last_calibration"), bad.name)

	def test_gauge_study(self):
		study = frappe.get_doc(
			{
				"doctype": "QMS Gauge Study",
				"gauge": "_QO-MIC",
				"operators": 2,
				"parts": 5,
				"trials": 2,
				"tolerance": 0.06,
			}
		)
		for trial, noise in ((1, 0.0), (2, 0.002)):
			for op, bias in (("A", 0.0), ("B", 0.001)):
				for part in range(1, 6):
					study.append(
						"readings",
						{
							"operator": op,
							"part": part,
							"trial": trial,
							"value": 20 + part * 0.01 + bias + noise,
						},
					)
		study.insert()
		self.assertTrue(study.verdict)
		self.assertGreater(study.ndc, 1)
		self.assertEqual(frappe.db.get_value("QMS Gauge", "_QO-MIC", "last_study"), study.name)


class TestCAPA(QualityOneTestCase):
	def test_stages_and_closing(self):
		from quality_one.utils.capa import create_capa

		capa = frappe.get_doc("QMS CAPA", create_capa("Burrs", "Other", problem="Burrs on shafts", item=ITEM))
		self.assertEqual(capa.status, "Containment")
		capa.containment = "Sorted"
		capa.containment_verified = 1
		capa.root_cause = "Worn tool"
		capa.append(
			"actions",
			{
				"action_type": "Corrective",
				"description": "New tool",
				"owner_user": "Administrator",
				"due_date": nowdate(),
			},
		)
		capa.save()
		self.assertEqual(capa.status, "Implementation")
		self.assertTrue(capa.actions[0].todo)
		capa.actions[0].status = "Done"
		capa.save()
		self.assertEqual(capa.status, "Verification")
		self.assertTrue(capa.effectiveness_due)
		with self.assertRaises(frappe.ValidationError):
			capa.close_capa()
		capa.effectiveness_result = "Effective"
		capa.save()
		capa.close_capa("done")
		self.assertEqual(frappe.db.get_value("QMS CAPA", capa.name, "status"), "Closed")
		self.assertEqual(frappe.db.get_value("ToDo", capa.actions[0].todo, "status"), "Closed")
