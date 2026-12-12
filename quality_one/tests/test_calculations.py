"""Pure tests for sampling, SPC, gauge R&R and quality arithmetic (no database needed).

Run with: bench --site <site> run-tests --app quality_one --module quality_one.tests.test_calculations
"""

import unittest
from datetime import date
from math import comb

from quality_one.utils import calculations as calc
from quality_one.utils import msa, sampling, spc


class TestCodeLetters(unittest.TestCase):
	def test_general_level_two(self):
		self.assertEqual(sampling.code_letter(1000, "II"), "J")
		self.assertEqual(sampling.code_letter(5000, "II"), "L")
		self.assertEqual(sampling.code_letter(50, "II"), "D")
		self.assertEqual(sampling.code_letter(2, "II"), "A")
		self.assertEqual(sampling.code_letter(600000, "II"), "Q")

	def test_other_levels_and_band_edges(self):
		self.assertEqual(sampling.code_letter(9, "S-1"), "A")
		self.assertEqual(sampling.code_letter(600000, "III"), "R")
		self.assertEqual(sampling.code_letter(1200, "I"), "G")
		self.assertEqual(sampling.code_letter(1201, "I"), "H")
		self.assertEqual(sampling.code_letter(3200, "S-4"), "G")
		with self.assertRaises(ValueError):
			sampling.code_letter(100, "IV")


class TestNormalPlans(unittest.TestCase):
	def test_known_plans_from_table_2a(self):
		cases = [
			("J", "2.5", 80, 5),
			("L", "1.5", 200, 7),
			("K", "4.0", 125, 10),
			("K", "0.65", 125, 2),
			("J", "1.0", 80, 2),
			("K", "0.10", 125, 0),
			("C", "10", 5, 1),
			("L", "6.5", 200, 21),
		]
		for letter, aql, n, ac in cases:
			with self.subTest(letter=letter, aql=aql):
				_used, size, acc = sampling.normal_plan(letter, aql)
				self.assertEqual((size, acc), (n, ac))

	def test_arrows(self):
		# down arrow: first plan below
		self.assertEqual(sampling.normal_plan("L", "0.15"), ("M", 315, 1))
		# up arrow: first plan above
		self.assertEqual(sampling.normal_plan("L", "0.10"), ("K", 125, 0))
		# far left of the table: down to the zero-acceptance plan
		self.assertEqual(sampling.normal_plan("A", "0.65"), ("F", 20, 0))
		# far right: up to the last plan of the column
		self.assertEqual(sampling.normal_plan("R", "1000")[2], 44)

	def test_plan_for_a_lot(self):
		p = sampling.plan(1000, "II", "2.5")
		self.assertEqual((p["letter"], p["sample_size"], p["ac"], p["re"]), ("J", 80, 5, 6))
		self.assertFalse(p["inspect_all"])

	def test_small_lot_is_inspected_completely(self):
		p = sampling.plan(5, "II", "0.65")
		self.assertTrue(p["inspect_all"])
		self.assertEqual((p["sample_size"], p["ac"]), (5, 0))

	def test_tightened_and_reduced(self):
		t = sampling.plan(1000, "II", "2.5", "Tightened")
		self.assertEqual((t["sample_size"], t["ac"]), (80, 3))
		r = sampling.plan(1000, "II", "2.5", "Reduced")
		self.assertEqual((r["letter"], r["sample_size"], r["ac"]), ("G", 32, 2))
		with self.assertRaises(ValueError):
			sampling.plan(1000, "II", "2.5", "Relaxed")

	def test_aql_values(self):
		self.assertEqual(sampling.normalise_aql("1"), "1.0")
		self.assertEqual(sampling.normalise_aql(0.065), "0.065")
		with self.assertRaises(ValueError):
			sampling.normalise_aql("0.3")
		self.assertEqual(sampling.tighter_aql("1.0"), "0.65")
		self.assertIsNone(sampling.tighter_aql("0.010"))
		# J at 2.5 accepts 5; one step tighter (1.5) the same row accepts 3
		self.assertEqual(sampling.tighter_acceptance("J", "2.5"), 3)
		self.assertEqual(sampling.tighter_acceptance("K", "0.15"), 0)

	def test_fixed_and_percentage(self):
		self.assertEqual(sampling.fixed_plan(100, 13)["sample_size"], 13)
		self.assertEqual(sampling.fixed_plan(10, 13)["sample_size"], 10)
		self.assertEqual(sampling.percentage_plan(250, 10)["sample_size"], 25)
		self.assertEqual(sampling.percentage_plan(7, 10)["sample_size"], 1)


class TestOperatingCharacteristic(unittest.TestCase):
	def test_binomial(self):
		expected = sum(comb(80, k) * 0.025**k * 0.975 ** (80 - k) for k in range(6))
		self.assertAlmostEqual(sampling.prob_accept(80, 5, 0.025), expected, places=10)
		self.assertGreater(sampling.prob_accept(80, 5, 0.025), 0.95)
		self.assertEqual(sampling.prob_accept(80, 5, 0), 1.0)

	def test_hypergeometric(self):
		self.assertAlmostEqual(sampling.prob_accept_hypergeometric(10, 2, 0, 1), 0.8)

	def test_curve_falls(self):
		curve = sampling.oc_curve(80, 5)
		self.assertEqual(curve[0], (0.0, 1.0))
		pas = [pa for _p, pa in curve]
		self.assertEqual(pas, sorted(pas, reverse=True))
		self.assertLess(pas[-1], 0.02)

	def test_aoql_and_risk_points(self):
		limit, at = sampling.aoql(80, 5, 1000)
		self.assertGreater(limit, 0.02)
		self.assertTrue(0.03 < at < 0.12)
		p95 = sampling.quality_at(80, 5, 0.95)
		self.assertAlmostEqual(sampling.prob_accept(80, 5, p95), 0.95, places=3)
		self.assertGreater(sampling.quality_at(80, 5, 0.10), p95)


class TestJudgement(unittest.TestCase):
	def test_defective_units_per_class(self):
		readings = [
			{"sample_no": 1, "defect_class": "Major", "conforming": False},
			{"sample_no": 1, "defect_class": "Major", "conforming": False},  # same unit
			{"sample_no": 4, "defect_class": "Major", "conforming": False},
			{"sample_no": 30, "defect_class": "Major", "conforming": False},  # beyond the Major sample
			{"sample_no": 2, "defect_class": "Minor", "conforming": False},
			{"sample_no": 3, "defect_class": "Minor", "conforming": True},
		]
		counts = sampling.count_defectives(readings, {"Major": 20, "Minor": 32, "Critical": 32})
		self.assertEqual(counts, {"Major": 2, "Minor": 1, "Critical": 0})

	def test_judge(self):
		plans = {"Critical": {"re": 1}, "Major": {"re": 3}}
		self.assertEqual(sampling.judge({"Major": 2}, plans)[0], "Accept")
		decision, reasons = sampling.judge({"Major": 3, "Critical": 1}, plans)
		self.assertEqual(decision, "Reject")
		self.assertEqual(len(reasons), 2)
		self.assertEqual(sampling.judge({}, plans, fixed_failures=1)[0], "Reject")


class TestSwitchingRules(unittest.TestCase):
	def run_lots(self, results, state=None, **kw):
		notes = []
		state = state or sampling.new_state()
		for accepted in results:
			state, note = sampling.next_state(state, accepted, **kw)
			if note:
				notes.append(note)
		return state, notes

	def test_two_of_five_rejected_tightens(self):
		state, notes = self.run_lots([True, False, True, True, False])
		self.assertEqual(state["severity"], "Tightened")
		self.assertEqual(len(notes), 1)

	def test_two_rejected_far_apart_stay_normal(self):
		state, _notes = self.run_lots([False, True, True, True, True, False])
		self.assertEqual(state["severity"], "Normal")

	def test_five_accepted_on_tightened_return_to_normal(self):
		state, _ = self.run_lots([False, False])
		state, notes = self.run_lots([True] * 5, state)
		self.assertEqual(state["severity"], "Normal")
		self.assertIn("Tightened → Normal", notes[0])

	def test_discontinue_after_five_rejections_on_tightened(self):
		state, _ = self.run_lots([False, False])
		state, _ = self.run_lots([False, True, False, False, True, False, False], state)
		self.assertEqual(state["severity"], "Discontinued")
		self.assertEqual(sampling.resume(state)["severity"], "Tightened")

	def test_switching_score_and_reduced(self):
		state, notes = self.run_lots([True] * 15, ac=1, allow_reduced=True)
		self.assertEqual(state["severity"], "Reduced")
		self.assertIn("Normal → Reduced", notes[0])
		state, notes = self.run_lots([False], state, ac=1, allow_reduced=True)
		self.assertEqual(state["severity"], "Normal")

	def test_no_reduced_without_approval(self):
		state, _ = self.run_lots([True] * 20, ac=1)
		self.assertEqual(state["severity"], "Normal")
		self.assertGreaterEqual(state["switching_score"], 30)

	def test_score_with_larger_acceptance_numbers(self):
		self.assertEqual(sampling.score_after(6, True, 5, True), 9)
		self.assertEqual(sampling.score_after(6, True, 5, False), 0)
		self.assertEqual(sampling.score_after(6, False, 0, False), 0)


class TestControlCharts(unittest.TestCase):
	def test_constants(self):
		k = spc.constants(5)
		self.assertAlmostEqual(k["A2"], 0.577, places=3)
		self.assertAlmostEqual(k["D4"], 2.114, places=3)
		self.assertEqual(k["D3"], 0.0)
		self.assertAlmostEqual(k["A3"], 1.427, places=3)
		self.assertAlmostEqual(k["B4"], 2.089, places=3)
		self.assertAlmostEqual(k["c4"], 0.9400, places=4)
		self.assertAlmostEqual(spc.constants(7)["D3"], 0.076, places=3)
		self.assertAlmostEqual(spc.constants(2)["A2"], 1.880, delta=0.001)
		self.assertAlmostEqual(spc.constants(6)["B3"], 0.030, places=3)

	def test_c4_and_d2_tables(self):
		for n in range(2, 11):
			self.assertAlmostEqual(spc.c4(n), spc.gamma_check(n), places=10)
			self.assertAlmostEqual(spc.d2_numeric(n), spc.D2[n], delta=0.002)

	def test_xbar_r(self):
		lim = spc.xbar_r_limits([[1, 2, 3], [2, 3, 4]])
		self.assertAlmostEqual(lim["cl"], 2.5)
		self.assertAlmostEqual(lim["r_cl"], 2.0)
		self.assertAlmostEqual(lim["ucl"], 2.5 + 3 / (1.693 * 3**0.5) * 2, places=6)
		self.assertAlmostEqual(lim["sigma"], 2 / 1.693, places=6)

	def test_xbar_s(self):
		lim = spc.xbar_s_limits([[1, 2, 3, 4, 5], [3, 4, 5, 6, 7]])
		sd = spc.stdev([1, 2, 3, 4, 5])
		self.assertAlmostEqual(lim["r_cl"], sd)
		self.assertAlmostEqual(lim["ucl"], 4 + spc.constants(5)["A3"] * sd)

	def test_individuals(self):
		lim = spc.imr_limits([10, 12, 11, 13])
		self.assertAlmostEqual(lim["cl"], 11.5)
		self.assertAlmostEqual(lim["r_cl"], 5 / 3)
		self.assertAlmostEqual(lim["ucl"], 11.5 + 3 * (5 / 3) / 1.128)
		self.assertAlmostEqual(lim["r_ucl"], 3.2686 * 5 / 3, places=3)

	def test_p_chart(self):
		lim = spc.p_limits([2, 4], [100, 100])
		self.assertAlmostEqual(lim["cl"], 0.03)
		self.assertAlmostEqual(lim["ucl"], 0.03 + 3 * (0.03 * 0.97 / 100) ** 0.5)
		self.assertEqual(lim["lcl"], 0.0)
		self.assertEqual(len(lim["points"]), 2)


class TestRunRules(unittest.TestCase):
	def rules(self, values, enabled=tuple(range(1, 9))):
		return {rule for _i, rule in spc.run_rules(values, 0.0, 1.0, enabled)}

	def test_rule_1(self):
		self.assertEqual(spc.run_rules([0, 0.5, 3.2, 0], 0, 1, (1,)), [(2, 1)])

	def test_rule_2(self):
		self.assertIn(2, self.rules([0.2] * 9, (2,)))
		self.assertNotIn(2, self.rules([0.2] * 8, (2,)))

	def test_rule_3(self):
		self.assertIn(3, self.rules([-1, -0.5, 0, 0.2, 0.4, 0.6], (3,)))

	def test_rule_4(self):
		self.assertIn(4, self.rules([0.5 if i % 2 else -0.5 for i in range(14)], (4,)))

	def test_rule_5(self):
		self.assertIn(5, self.rules([2.5, 0, 2.2], (5,)))
		self.assertNotIn(5, self.rules([2.5, 0, -2.2], (5,)))

	def test_rule_6(self):
		self.assertIn(6, self.rules([1.5, 1.2, 0, 1.1, 1.3], (6,)))

	def test_rule_7(self):
		self.assertIn(7, self.rules([0.1 * ((-1) ** i) for i in range(15)], (7,)))

	def test_rule_8(self):
		self.assertIn(8, self.rules([1.5, -1.5] * 4, (8,)))

	def test_varying_limits(self):
		found = spc.run_rules([0.05, 0.2], 0.03, 0.01, (1,), ucl=[0.08, 0.1], lcl=[0, 0])
		self.assertEqual(found, [(1, 1)])


class TestCapability(unittest.TestCase):
	def test_indices(self):
		values = [9.75, 10.0, 10.25, 10.0]
		cap = spc.capability(values, lsl=9.0, usl=11.0, sigma_within=0.25)
		self.assertAlmostEqual(cap["cp"], 2 / 1.5)
		self.assertAlmostEqual(cap["cpk"], 2 / 1.5)
		self.assertAlmostEqual(cap["expected_ppm"], 63.34, places=1)
		self.assertEqual(cap["observed_ppm"], 0)
		self.assertIn("ppk", cap)

	def test_one_sided(self):
		cap = spc.capability([1.0, 1.2, 0.8, 1.0], usl=2.0, sigma_within=0.2)
		self.assertNotIn("cp", cap)
		self.assertAlmostEqual(cap["cpk"], 1 / 0.6)

	def test_status_and_histogram(self):
		self.assertEqual(spc.capability_status(1.5), "Capable")
		self.assertEqual(spc.capability_status(1.1), "Marginal")
		self.assertEqual(spc.capability_status(0.7), "Not Capable")
		self.assertEqual(spc.capability_status(None), "")
		bins = spc.histogram([1, 2, 2, 3, 9], bins=4, lsl=0, usl=10)
		self.assertEqual(sum(b["count"] for b in bins), 5)
		self.assertEqual(bins[0]["from"], 0)


class TestGaugeRR(unittest.TestCase):
	def readings(self, bias=0.05):
		rows = []
		for part in range(1, 6):
			for trial, noise in ((1, 0.0), (2, 0.02)):
				rows.append({"operator": "A", "part": part, "trial": trial, "value": 10 + part + noise})
				rows.append(
					{"operator": "B", "part": part, "trial": trial, "value": 10 + part + bias + noise}
				)
		return rows

	def test_average_and_range(self):
		r = msa.average_and_range(self.readings())
		self.assertAlmostEqual(r["ev"], 0.02 * 0.8862, places=6)
		self.assertAlmostEqual(r["av"], ((0.05 * 0.7071) ** 2 - (0.02 * 0.8862) ** 2 / 10) ** 0.5, places=6)
		self.assertAlmostEqual(r["pv"], 4 * 0.4030, places=6)
		self.assertAlmostEqual(r["pct_grr"], 2.43, places=1)
		self.assertEqual(r["verdict"], "Acceptable")
		self.assertEqual(r["ndc"], 58)

	def test_anova(self):
		r = msa.anova(self.readings())
		self.assertAlmostEqual(r["ev"], 0.0002**0.5, places=6)
		self.assertLess(r["pct_grr"], 10)
		self.assertIn("Part x Operator", r["table"])

	def test_bias_makes_it_worse(self):
		good = msa.average_and_range(self.readings(0.01), tolerance=2.0)
		bad = msa.average_and_range(self.readings(0.5), tolerance=2.0)
		self.assertGreater(bad["pct_grr"], good["pct_grr"])
		self.assertEqual(bad["verdict"], "Not Acceptable")

	def test_unbalanced_study_refused(self):
		with self.assertRaises(ValueError):
			msa.average_and_range(self.readings()[:-1])


class TestConformity(unittest.TestCase):
	def test_conforms_and_limits(self):
		self.assertTrue(calc.conforms(10, 9, 11))
		self.assertFalse(calc.conforms(11.01, 9, 11))
		self.assertTrue(calc.conforms(0, None, 0.5))
		self.assertEqual(calc.limits_of({"lsl": 0, "usl": 2, "has_lsl": 1, "has_usl": 0}), (0.0, None))
		self.assertEqual(
			calc.validate_limits(5, 6, 4),
			[
				"The lower limit must be below the upper limit",
				"The nominal value is below the lower limit",
				"The nominal value is above the upper limit",
			],
		)

	def test_summary(self):
		s = calc.summarise([9, 10, 11, 12], 9, 11)
		self.assertEqual(
			(s["measured"], s["nonconforming"], s["min_value"], s["max_value"]), (4, 1, 9.0, 12.0)
		)
		self.assertAlmostEqual(s["mean"], 10.5)
		self.assertEqual(calc.worst_severity(["Minor", "Critical", "Major"]), "Critical")


class TestSuppliers(unittest.TestCase):
	def test_ppm_and_scores(self):
		self.assertEqual(calc.ppm(5, 10000), 500)
		self.assertEqual(calc.ppm(5, 0), 0)
		self.assertEqual(calc.ppm_score(500, 500), 100)
		self.assertEqual(calc.ppm_score(5000, 500), 0)
		self.assertAlmostEqual(calc.ppm_score(2750, 500), 50)
		self.assertEqual(calc.supplier_score(500, 500, 90, None), (96.2, "A"))
		self.assertEqual(calc.supplier_score(5000, 500, 50, 0)[1], "D")
		self.assertEqual(calc.grade(80), "B")
		self.assertEqual(calc.next_month(date(2026, 12, 15)), date(2027, 1, 1))


class TestFMEA(unittest.TestCase):
	def test_rpn_and_priority(self):
		self.assertEqual(calc.rpn(8, 3, 4), 96)
		self.assertEqual(calc.rpn(8, 0, 4), 0)
		with self.assertRaises(ValueError):
			calc.rpn(11, 1, 1)
		self.assertEqual(calc.fmea_priority(9, 2, 2), "High")
		self.assertEqual(calc.fmea_priority(5, 6, 4), "High")
		self.assertEqual(calc.fmea_priority(7, 2, 2), "Medium")
		self.assertEqual(calc.fmea_priority(5, 3, 4), "Medium")
		self.assertEqual(calc.fmea_priority(4, 2, 2), "Low")


class TestCalibration(unittest.TestCase):
	def test_status(self):
		today = date(2026, 12, 12)
		self.assertEqual(calc.next_due(date(2026, 1, 1), 365), date(2027, 1, 1))
		self.assertEqual(calc.calibration_status(date(2027, 6, 1), today), "Calibrated")
		self.assertEqual(calc.calibration_status(date(2026, 12, 20), today), "Due Soon")
		self.assertEqual(calc.calibration_status(date(2026, 12, 1), today), "Overdue")
		self.assertEqual(calc.calibration_status(None, today), "Not Calibrated")
		self.assertEqual(calc.calibration_status(date(2027, 6, 1), today, last_result="Fail"), "Failed")
		self.assertTrue(calc.gauge_usable("Active", "Due Soon"))
		self.assertFalse(calc.gauge_usable("Active", "Overdue"))

	def test_points(self):
		self.assertEqual(calc.point_check(10, 10.004, 0.005)[1], True)
		error, ok = calc.point_check(10, 9.99, 0.005)
		self.assertFalse(ok)
		self.assertAlmostEqual(error, -0.01)
		self.assertEqual(calc.tur(0.02, 0.005), 4)


class TestCAPA(unittest.TestCase):
	def test_stages(self):
		c = {"capa_type": "Corrective"}
		self.assertEqual(calc.capa_stage(c)[0], "Open")
		c["problem"] = "Burrs on shaft"
		self.assertEqual(calc.capa_stage(c)[0], "Containment")
		c.update(containment="Sorted stock", containment_verified=1)
		self.assertEqual(calc.capa_stage(c)[0], "Root Cause")
		c["root_cause"] = "Worn deburring tool"
		self.assertEqual(calc.capa_stage(c)[0], "Action Plan")
		c["actions"] = [{"action_type": "Corrective", "status": "Open"}]
		self.assertEqual(calc.capa_stage(c)[0], "Implementation")
		c["actions"][0]["status"] = "Done"
		self.assertEqual(calc.capa_stage(c)[0], "Verification")
		self.assertTrue(calc.can_close_capa(c))
		c["effectiveness_result"] = "Effective"
		self.assertEqual(calc.can_close_capa(c), [])
		self.assertEqual(calc.capa_stage(dict(c, closed=True))[0], "Closed")

	def test_preventive_skips_containment(self):
		self.assertEqual(calc.capa_stage({"capa_type": "Preventive", "problem": "Risk"})[0], "Root Cause")


class TestNonconformance(unittest.TestCase):
	def test_dispositions(self):
		rows = [
			{"disposition": "Scrap", "qty": 4, "status": "Done"},
			{"disposition": "Rework", "qty": 6, "status": "Planned"},
		]
		self.assertEqual(calc.check_dispositions(10, rows), [])
		self.assertFalse(calc.disposition_complete(10, rows))
		rows[1]["status"] = "Done"
		self.assertTrue(calc.disposition_complete(10, rows))
		self.assertEqual(len(calc.check_dispositions(8, rows)), 1)
		self.assertEqual(len(calc.check_dispositions(10, [{"disposition": "Burn", "qty": 0}])), 2)
		self.assertEqual(calc.ncr_cost(rows, 2.5), 10.0)

	def test_mrb(self):
		self.assertTrue(calc.needs_mrb("Major"))
		self.assertFalse(calc.needs_mrb("Minor"))
		self.assertTrue(calc.needs_mrb("Minor", True))


class TestReportingHelpers(unittest.TestCase):
	def test_pareto(self):
		rows = calc.pareto({"Burr": 5, "Scratch": 3, "Dent": 2})
		self.assertEqual([r["key"] for r in rows], ["Burr", "Scratch", "Dent"])
		self.assertAlmostEqual(rows[0]["pct"], 50)
		self.assertAlmostEqual(rows[-1]["cumulative_pct"], 100)

	def test_ageing_and_tokens(self):
		self.assertEqual(calc.age_bucket(3), "0-7 days")
		self.assertEqual(calc.age_bucket(45), "31-60 days")
		self.assertEqual(calc.age_bucket(400), "Over 90 days")
		h = calc.hash_token("abc", "secret")
		self.assertTrue(calc.token_matches("abc", h, "secret"))
		self.assertFalse(calc.token_matches("abd", h, "secret"))
		self.assertFalse(calc.token_matches("", h, "secret"))


if __name__ == "__main__":
	unittest.main()
