"""SPC on top of inspection lots: subgroups from lot readings, control limits, rule signals and capability."""

from math import sqrt

import frappe
from frappe import _
from frappe.utils import cint, flt, get_datetime, now_datetime

from quality_one.utils import spc
from quality_one.utils.calculations import limits_of, safe_round
from quality_one.utils.settings import setting_int, today

WINDOW = 120  # points shown and checked against the rules


def parse_readings(text) -> list[float]:
	values = []
	for part in str(text or "").replace(",", "\n").replace(";", "\n").split():
		try:
			values.append(float(part))
		except ValueError:
			frappe.throw(_("{0} is not a number.").format(part))
	return values


def charts_for(item: str, characteristic: str, stage: str | None) -> list:
	return [
		c
		for c in frappe.get_all(
			"QMS SPC Chart",
			filters={"item": item, "characteristic": characteristic, "is_active": 1},
			fields=["name", "chart_type", "subgroup_size", "stage"],
		)
		if not c.stage or c.stage == stage
	]


def add_lot(lot, only_chart: str | None = None, recompute_after: bool = True) -> set:
	"""One subgroup per chart from a decided lot: the first readings (Xbar), their mean (I-MR) or the
	defective units (p). Returns the charts that got a subgroup."""
	touched = set()
	for res in lot.results:
		charts = charts_for(lot.item, res.characteristic, lot.stage)
		if only_chart:
			charts = [c for c in charts if c.name == only_chart]
		if not charts:
			continue
		rows = sorted(
			(r for r in lot.readings if r.characteristic == res.characteristic and r.result),
			key=lambda r: cint(r.sample_no),
		)
		values = [flt(r.value) for r in rows]
		for chart in charts:
			doc = {"doctype": "QMS SPC Subgroup", "chart": chart.name, "inspection_lot": lot.name}
			doc["subgroup_time"] = get_datetime(
				f"{lot.inspection_date or today()} {now_datetime().strftime('%H:%M:%S')}"
			)
			if chart.chart_type == "p":
				if not cint(res.measured):
					continue
				doc.update(inspected=cint(res.measured), defectives=cint(res.nonconforming))
			elif res.characteristic_type == "Attribute":
				continue
			elif chart.chart_type == "I-MR":
				if not values:
					continue
				doc["readings"] = f"{sum(values) / len(values):.6g}"
			else:
				size = max(2, cint(chart.subgroup_size) or 5)
				if len(values) < 2:
					continue
				doc["readings"] = "\n".join(f"{v:.6g}" for v in values[:size])
			sub = frappe.get_doc(doc)
			sub.flags.skip_recompute = True
			sub.insert(ignore_permissions=True)
			touched.add(chart.name)
	if recompute_after:
		for name in touched:
			recompute(name)
	return touched


def remove_lot(lot) -> None:
	charts = set()
	for sub in frappe.get_all(
		"QMS SPC Subgroup", filters={"inspection_lot": lot.name}, fields=["name", "chart"]
	):
		frappe.db.delete("QMS SPC Signal", {"subgroup": sub.name})
		frappe.delete_doc(
			"QMS SPC Subgroup", sub.name, ignore_permissions=True, force=True, delete_permanently=True
		)
		charts.add(sub.chart)
	for name in charts:
		recompute(name)


def backfill(chart_name: str) -> int:
	"""Make subgroups for decided lots of the chart's item that have readings but no subgroup yet."""
	chart = frappe.get_doc("QMS SPC Chart", chart_name)
	done = set(frappe.get_all("QMS SPC Subgroup", filters={"chart": chart.name}, pluck="inspection_lot"))
	filters = {"item": chart.item, "docstatus": 1}
	if chart.stage:
		filters["stage"] = chart.stage
	count = 0
	for name in frappe.get_all(
		"QMS Inspection Lot", filters=filters, order_by="inspection_date asc, creation asc", pluck="name"
	):
		if name not in done and add_lot(
			frappe.get_doc("QMS Inspection Lot", name), chart.name, recompute_after=False
		):
			count += 1
	recompute(chart.name)
	return count


# ----------------------------------------------------------------------------- limits, rules, capability


def series(chart) -> list:
	return frappe.get_all(
		"QMS SPC Subgroup",
		filters={"chart": chart.name},
		fields=[
			"name",
			"subgroup_time",
			"readings",
			"n",
			"mean",
			"range_value",
			"std_dev",
			"moving_range",
			"inspected",
			"defectives",
			"fraction_defective",
			"excluded",
			"inspection_lot",
		],
		order_by="subgroup_time asc, creation asc",
	)


def compute_limits(chart, subs: list) -> dict:
	base = [s for s in subs if not s.excluded][-max(cint(chart.baseline_subgroups) or 25, 2) :]
	if chart.chart_type == "p":
		return spc.limits(
			"p", defectives=[cint(s.defectives) for s in base], inspected=[cint(s.inspected) for s in base]
		)
	if chart.chart_type == "I-MR":
		return spc.limits("I-MR", values=[flt(s.mean) for s in base])
	groups = [parse_readings(s.readings) for s in base]
	groups = [g for g in groups if len(g) >= 2]
	if not groups:
		return {}
	kind = chart.chart_type
	if kind == "Xbar-R" and round(sum(len(g) for g in groups) / len(groups)) > 25:
		kind = "Xbar-S"
	return spc.limits(kind, subgroups=groups)


def recompute(chart_name: str) -> None:
	"""Save the chart: its validate refreshes limits, signals and capability (see refresh)."""
	chart = frappe.get_doc("QMS SPC Chart", chart_name)
	chart.flags.ignore_permissions = True
	chart.save()


def refresh(chart) -> list:
	"""Limits (unless frozen), rule signals and capability of a chart, in memory; returns new signals."""
	if chart.is_new():
		return []
	subs = series(chart)
	# moving ranges follow the order of the points
	if chart.chart_type == "I-MR":
		previous = None
		for s in subs:
			mr = abs(flt(s.mean) - previous) if previous is not None else 0
			if abs(flt(s.moving_range) - mr) > 1e-12:
				frappe.db.set_value("QMS SPC Subgroup", s.name, "moving_range", mr, update_modified=False)
				s.moving_range = mr
			previous = flt(s.mean)
	if not chart.limits_frozen or not chart.center_line:
		lim = compute_limits(chart, subs)
		chart.center_line = lim.get("cl", 0)
		chart.ucl = lim.get("ucl", 0)
		chart.lcl = lim.get("lcl", 0)
		chart.spread_center = lim.get("r_cl", 0)
		chart.spread_ucl = lim.get("r_ucl", 0)
		chart.spread_lcl = lim.get("r_lcl", 0)
		chart.sigma_within = lim.get("sigma", 0)
	new_signals = check_rules(chart, subs)
	capability(chart, subs)
	chart.subgroup_count = len(subs)
	chart.open_signals = frappe.db.count("QMS SPC Signal", {"chart": chart.name, "status": ["!=", "Closed"]})
	if new_signals:
		chart.last_signal_on = now_datetime()
	return new_signals


def raise_ncrs(chart, signals: list) -> None:
	if not chart.raise_ncr:
		return
	from quality_one.utils.nonconformance import create_from_signal

	for signal in signals:
		if signal.rule == 1 and signal.plot == "Location":
			create_from_signal(signal)


def enabled_rules(chart) -> tuple:
	return tuple(n for n in range(1, 9) if chart.get(f"rule_{n}"))


def location_sigma(chart, subs) -> float:
	if chart.chart_type == "I-MR":
		return flt(chart.sigma_within)
	if chart.chart_type == "p":
		return 0.0
	sizes = [cint(s.n) for s in subs if cint(s.n)] or [cint(chart.subgroup_size) or 5]
	n = sum(sizes) / len(sizes)
	return flt(chart.ucl - chart.center_line) / 3 if chart.ucl else flt(chart.sigma_within) / sqrt(n)


def check_rules(chart, subs: list) -> list:
	"""Signals for points that break an enabled rule and have not been signalled before."""
	if not chart.center_line and chart.chart_type != "p":
		return []
	window = subs[-WINDOW:]
	found = []
	rules = enabled_rules(chart)
	if chart.chart_type == "p":
		pbar = flt(chart.center_line)
		ucl, lcl = [], []
		for s in window:
			half = 3 * sqrt(pbar * (1 - pbar) / cint(s.inspected)) if cint(s.inspected) else 0
			ucl.append(min(1.0, pbar + half))
			lcl.append(max(0.0, pbar - half))
		points = [flt(s.fraction_defective) for s in window]
		found += [(i, r, "Location") for i, r in spc.run_rules(points, pbar, 0, (1,), ucl=ucl, lcl=lcl)]
	else:
		points = [flt(s.mean) for s in window]
		found += [
			(i, r, "Location")
			for i, r in spc.run_rules(points, chart.center_line, location_sigma(chart, window), rules)
		]
		spread_field = (
			"moving_range"
			if chart.chart_type == "I-MR"
			else ("std_dev" if chart.chart_type == "Xbar-S" else "range_value")
		)
		spread = [flt(s.get(spread_field)) for s in window]
		if chart.chart_type == "I-MR":
			spread, offset = spread[1:], 1
		else:
			offset = 0
		if chart.spread_ucl:
			found += [
				(i + offset, r, "Spread")
				for i, r in spc.run_rules(
					spread, chart.spread_center, 0, (1,), ucl=chart.spread_ucl, lcl=chart.spread_lcl
				)
			]
	existing = {
		(s.subgroup, s.rule, s.plot)
		for s in frappe.get_all(
			"QMS SPC Signal", filters={"chart": chart.name}, fields=["subgroup", "rule", "plot"]
		)
	}
	new = []
	for i, rule, plot in found:
		sub = window[i]
		if sub.excluded or (sub.name, rule, plot) in existing:
			continue
		value = (
			sub.fraction_defective if chart.chart_type == "p" else (sub.mean if plot == "Location" else None)
		)
		signal = frappe.get_doc(
			{
				"doctype": "QMS SPC Signal",
				"chart": chart.name,
				"subgroup": sub.name,
				"rule": rule,
				"rule_text": _(spc.RULES[rule]),
				"plot": plot,
				"value": flt(value),
				"detected_on": now_datetime(),
				"status": "Open",
			}
		)
		signal.insert(ignore_permissions=True)
		existing.add((sub.name, rule, plot))
		new.append(signal)
	return new


def capability(chart, subs: list) -> None:
	lsl, usl = limits_of(chart)
	base = [s for s in subs if not s.excluded][-max(cint(chart.baseline_subgroups) or 25, 2) :]
	if chart.chart_type == "p":
		values = []
	elif chart.chart_type == "I-MR":
		values = [flt(s.mean) for s in base]
	else:
		values = [v for s in base for v in parse_readings(s.readings)]
	cap = spc.capability(values, lsl, usl, flt(chart.sigma_within) or None) if values else {}
	chart.process_mean = safe_round(cap.get("mean"), 6) or 0
	chart.sigma_overall = safe_round(cap.get("sigma_overall"), 6) or 0
	chart.cp = safe_round(cap.get("cp"), 3) or 0
	chart.cpk = safe_round(cap.get("cpk"), 3) or 0
	chart.pp = safe_round(cap.get("pp"), 3) or 0
	chart.ppk = safe_round(cap.get("ppk"), 3) or 0
	chart.expected_ppm = safe_round(cap.get("expected_ppm"), 1) or 0
	chart.capability_status = (
		spc.capability_status(cap.get("cpk")) if (lsl is not None or usl is not None) and values else ""
	)


# ----------------------------------------------------------------------------- for the chart form


def chart_data(chart_name: str) -> dict:
	chart = frappe.get_doc("QMS SPC Chart", chart_name)
	chart.check_permission("read")
	subs = series(chart)[-WINDOW:]
	signals: dict = {}
	for s in frappe.get_all(
		"QMS SPC Signal",
		filters={"chart": chart.name, "subgroup": ["in", [x.name for x in subs] or [""]]},
		fields=["subgroup", "rule", "plot", "status"],
	):
		signals.setdefault(s.subgroup, []).append(s)
	lsl, usl = limits_of(chart)
	points = []
	for s in subs:
		point = {
			"name": s.name,
			"label": str(s.subgroup_time)[:16],
			"lot": s.inspection_lot,
			"excluded": s.excluded,
			"signals": [f"{x.plot[0]}{x.rule}" for x in signals.get(s.name, [])],
		}
		if chart.chart_type == "p":
			pbar = flt(chart.center_line)
			half = 3 * sqrt(pbar * (1 - pbar) / cint(s.inspected)) if cint(s.inspected) else 0
			point.update(
				value=flt(s.fraction_defective), ucl=min(1.0, pbar + half), lcl=max(0.0, pbar - half)
			)
		else:
			spread = {"I-MR": s.moving_range, "Xbar-S": s.std_dev}.get(chart.chart_type, s.range_value)
			point.update(value=flt(s.mean), spread=flt(spread))
		points.append(point)
	values = []
	if chart.chart_type not in ("p", "I-MR"):
		values = [v for s in subs if not s.excluded for v in parse_readings(s.readings)]
	elif chart.chart_type == "I-MR":
		values = [flt(s.mean) for s in subs if not s.excluded]
	return {
		"chart_type": chart.chart_type,
		"points": points,
		"limits": {
			"cl": chart.center_line,
			"ucl": chart.ucl,
			"lcl": chart.lcl,
			"spread_cl": chart.spread_center,
			"spread_ucl": chart.spread_ucl,
			"spread_lcl": chart.spread_lcl,
		},
		"spec": {"lsl": lsl, "usl": usl, "target": chart.target or None},
		"histogram": spc.histogram(values, 14, lsl, usl) if values else [],
		"capability": {
			"cp": chart.cp,
			"cpk": chart.cpk,
			"pp": chart.pp,
			"ppk": chart.ppk,
			"mean": chart.process_mean,
			"sigma_within": chart.sigma_within,
			"sigma_overall": chart.sigma_overall,
			"expected_ppm": chart.expected_ppm,
			"status": chart.capability_status,
		},
		"open_signals": chart.open_signals,
		"frozen": chart.limits_frozen,
	}


def freeze_limits(chart_name: str, freeze: bool = True) -> None:
	chart = frappe.get_doc("QMS SPC Chart", chart_name)
	chart.check_permission("write")
	chart.limits_frozen = 1 if freeze else 0
	chart.save()
