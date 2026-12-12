"""Measurement system analysis with no Frappe imports: gauge repeatability and reproducibility by the
average and range method (AIAG MSA, 4th edition constants) and by two-way ANOVA."""

from math import floor, sqrt

# 1 / d2* for the number of trials, operators and parts (AIAG MSA 4th edition)
K1 = {2: 0.8862, 3: 0.5908}
K2 = {2: 0.7071, 3: 0.5231}
K3 = {2: 0.7071, 3: 0.5231, 4: 0.4467, 5: 0.4030, 6: 0.3742, 7: 0.3534, 8: 0.3375, 9: 0.3249, 10: 0.3146}


def _mean(values):
	values = list(values)
	return sum(values) / len(values) if values else 0.0


def arrange(readings) -> tuple[list, list, int, dict]:
	"""readings: [{"operator", "part", "trial", "value"}] → (operators, parts, trials, {(op, part): [values]})."""
	cells: dict = {}
	for r in readings:
		cells.setdefault((str(r["operator"]), int(r["part"])), []).append(float(r["value"]))
	operators = sorted({k[0] for k in cells})
	parts = sorted({k[1] for k in cells})
	trials = min((len(v) for v in cells.values()), default=0)
	missing = [
		(o, p) for o in operators for p in parts if len(cells.get((o, p), [])) < trials or (o, p) not in cells
	]
	if missing:
		raise ValueError(
			f"Every operator must measure every part the same number of times; missing {missing[:3]}"
		)
	if any(len(v) != trials for v in cells.values()):
		raise ValueError("Every operator must measure every part the same number of times")
	return operators, parts, trials, cells


def verdict(pct_grr: float) -> str:
	if pct_grr < 10:
		return "Acceptable"
	if pct_grr <= 30:
		return "Conditionally Acceptable"
	return "Not Acceptable"


def _finish(ev, av, pv, tolerance=None, extra=None) -> dict:
	grr = sqrt(ev**2 + av**2)
	tv = sqrt(grr**2 + pv**2)
	out = {
		"ev": ev,
		"av": av,
		"grr": grr,
		"pv": pv,
		"tv": tv,
		"pct_ev": 100 * ev / tv if tv else 0.0,
		"pct_av": 100 * av / tv if tv else 0.0,
		"pct_grr": 100 * grr / tv if tv else 0.0,
		"pct_pv": 100 * pv / tv if tv else 0.0,
		"ndc": max(1, floor(1.41 * pv / grr)) if grr else 0,
		"pct_tolerance": (100 * 6 * grr / tolerance) if tolerance else None,
	}
	out["verdict"] = verdict(out["pct_grr"] if not tolerance else max(out["pct_grr"], out["pct_tolerance"]))
	out.update(extra or {})
	return out


def average_and_range(readings, tolerance: float | None = None) -> dict:
	"""Gauge R&R by the average and range method. Results are standard deviations."""
	operators, parts, trials, cells = arrange(readings)
	if trials not in K1:
		raise ValueError("The average and range method needs 2 or 3 trials")
	if len(operators) not in K2:
		raise ValueError("The average and range method needs 2 or 3 operators")
	if len(parts) not in K3:
		raise ValueError("The average and range method needs 2 to 10 parts")
	r_bar_bar = _mean(_mean(max(cells[(o, p)]) - min(cells[(o, p)]) for p in parts) for o in operators)
	op_means = [_mean(v for p in parts for v in cells[(o, p)]) for o in operators]
	part_means = [_mean(v for o in operators for v in cells[(o, p)]) for p in parts]
	x_diff = max(op_means) - min(op_means)
	r_p = max(part_means) - min(part_means)
	ev = r_bar_bar * K1[trials]
	av_sq = (x_diff * K2[len(operators)]) ** 2 - ev**2 / (len(parts) * trials)
	av = sqrt(av_sq) if av_sq > 0 else 0.0
	pv = r_p * K3[len(parts)]
	return _finish(
		ev,
		av,
		pv,
		tolerance,
		{"method": "Average and Range", "r_bar_bar": r_bar_bar, "x_diff": x_diff, "r_p": r_p},
	)


def anova(readings, tolerance: float | None = None) -> dict:
	"""Gauge R&R by two-way ANOVA (parts x operators with interaction)."""
	operators, parts, r, cells = arrange(readings)
	o, p = len(operators), len(parts)
	if r < 2 or o < 2 or p < 2:
		raise ValueError("ANOVA needs at least 2 operators, 2 parts and 2 trials")
	all_values = [v for vals in cells.values() for v in vals]
	grand = _mean(all_values)
	part_mean = {pt: _mean(v for op in operators for v in cells[(op, pt)]) for pt in parts}
	op_mean = {op: _mean(v for pt in parts for v in cells[(op, pt)]) for op in operators}
	cell_mean = {k: _mean(v) for k, v in cells.items()}
	ss_total = sum((v - grand) ** 2 for v in all_values)
	ss_part = o * r * sum((m - grand) ** 2 for m in part_mean.values())
	ss_oper = p * r * sum((m - grand) ** 2 for m in op_mean.values())
	ss_int = r * sum(
		(cell_mean[(op, pt)] - part_mean[pt] - op_mean[op] + grand) ** 2 for op in operators for pt in parts
	)
	ss_eq = ss_total - ss_part - ss_oper - ss_int
	ms_part = ss_part / (p - 1)
	ms_oper = ss_oper / (o - 1)
	ms_int = ss_int / ((p - 1) * (o - 1))
	ms_eq = ss_eq / (p * o * (r - 1))
	var_eq = ms_eq
	var_int = max(0.0, (ms_int - ms_eq) / r)
	var_oper = max(0.0, (ms_oper - ms_int) / (p * r))
	var_part = max(0.0, (ms_part - ms_int) / (o * r))
	return _finish(
		sqrt(var_eq),
		sqrt(var_oper + var_int),
		sqrt(var_part),
		tolerance,
		{
			"method": "ANOVA",
			"table": {
				"Part": (p - 1, ss_part, ms_part),
				"Operator": (o - 1, ss_oper, ms_oper),
				"Part x Operator": ((p - 1) * (o - 1), ss_int, ms_int),
				"Repeatability": (p * o * (r - 1), ss_eq, ms_eq),
				"Total": (p * o * r - 1, ss_total, None),
			},
		},
	)


def study(readings, method: str = "Average and Range", tolerance: float | None = None) -> dict:
	return anova(readings, tolerance) if method == "ANOVA" else average_and_range(readings, tolerance)
