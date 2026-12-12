"""Statistical process control with no Frappe imports: control chart constants and limits, the eight
Nelson run rules and process capability."""

from itertools import pairwise
from math import erf, exp, gamma, isfinite, lgamma, pi, sqrt

# d2 and d3 for subgroup sizes 2..25 (range charts); c4 and the S chart factors are computed exactly.
D2 = {
	2: 1.128, 3: 1.693, 4: 2.059, 5: 2.326, 6: 2.534, 7: 2.704, 8: 2.847, 9: 2.970, 10: 3.078,
	11: 3.173, 12: 3.258, 13: 3.336, 14: 3.407, 15: 3.472, 16: 3.532, 17: 3.588, 18: 3.640,
	19: 3.689, 20: 3.735, 21: 3.778, 22: 3.819, 23: 3.858, 24: 3.895, 25: 3.931,
}  # fmt: skip
D3 = {
	2: 0.853, 3: 0.888, 4: 0.880, 5: 0.864, 6: 0.848, 7: 0.833, 8: 0.820, 9: 0.808, 10: 0.797,
	11: 0.787, 12: 0.778, 13: 0.770, 14: 0.763, 15: 0.756, 16: 0.750, 17: 0.744, 18: 0.739,
	19: 0.734, 20: 0.729, 21: 0.724, 22: 0.720, 23: 0.716, 24: 0.712, 25: 0.708,
}  # fmt: skip

RULES = {
	1: "One point beyond 3 sigma",
	2: "Nine points in a row on the same side of the center line",
	3: "Six points in a row steadily increasing or decreasing",
	4: "Fourteen points in a row alternating up and down",
	5: "Two of three points beyond 2 sigma on the same side",
	6: "Four of five points beyond 1 sigma on the same side",
	7: "Fifteen points in a row within 1 sigma",
	8: "Eight points in a row beyond 1 sigma on either side",
}
CHART_TYPES = ("Xbar-R", "Xbar-S", "I-MR", "p")


def mean(values):
	values = list(values)
	return sum(values) / len(values) if values else 0.0


def stdev(values):
	"""Sample standard deviation (n - 1)."""
	values = list(values)
	if len(values) < 2:
		return 0.0
	m = mean(values)
	return sqrt(sum((v - m) ** 2 for v in values) / (len(values) - 1))


def c4(n: int) -> float:
	if n < 2:
		raise ValueError("c4 needs n >= 2")
	return sqrt(2.0 / (n - 1)) * exp(lgamma(n / 2) - lgamma((n - 1) / 2))


def constants(n: int) -> dict:
	"""A2, D3, D4, A3, B3, B4, d2, c4 for subgroup size n."""
	if n < 2:
		raise ValueError("Subgroups need at least 2 readings")
	k = {"c4": c4(n)}
	spread = sqrt(1 - k["c4"] ** 2) / k["c4"]
	k.update(A3=3 / (k["c4"] * sqrt(n)), B3=max(0.0, 1 - 3 * spread), B4=1 + 3 * spread)
	if n in D2:
		d2, d3 = D2[n], D3[n]
		k.update(d2=d2, d3=d3, A2=3 / (d2 * sqrt(n)), D3=max(0.0, 1 - 3 * d3 / d2), D4=1 + 3 * d3 / d2)
	return k


def d2_numeric(n: int, steps: int = 4000) -> float:
	"""d2 = expected range of n standard normal values, by numerical integration (a check on the table)."""
	lo, hi = -8.0, 8.0
	h = (hi - lo) / steps
	total = 0.0
	for i in range(steps + 1):
		x = lo + i * h
		f = 1 - (1 - phi(x)) ** n - phi(x) ** n
		total += f * (0.5 if i in (0, steps) else 1.0)
	return total * h


def phi(z: float) -> float:
	"""Standard normal cumulative distribution."""
	return 0.5 * (1 + erf(z / sqrt(2)))


def subgroup_stats(values) -> dict:
	values = [float(v) for v in values]
	return {
		"n": len(values),
		"mean": mean(values),
		"range": (max(values) - min(values)) if values else 0.0,
		"std_dev": stdev(values),
	}


def xbar_r_limits(subgroups) -> dict:
	"""Limits from subgroups of equal size n (2..25): {cl, ucl, lcl, r_cl, r_ucl, r_lcl, sigma}."""
	stats = [subgroup_stats(s) for s in subgroups if len(s) >= 2]
	if not stats:
		return {}
	n = round(mean(s["n"] for s in stats))
	k = constants(n)
	if "d2" not in k:
		raise ValueError("Range charts need subgroups of 2 to 25; use Xbar-S")
	xbb = mean(s["mean"] for s in stats)
	rbar = mean(s["range"] for s in stats)
	return {
		"n": n,
		"cl": xbb,
		"ucl": xbb + k["A2"] * rbar,
		"lcl": xbb - k["A2"] * rbar,
		"r_cl": rbar,
		"r_ucl": k["D4"] * rbar,
		"r_lcl": k["D3"] * rbar,
		"sigma": rbar / k["d2"],
	}


def xbar_s_limits(subgroups) -> dict:
	stats = [subgroup_stats(s) for s in subgroups if len(s) >= 2]
	if not stats:
		return {}
	n = round(mean(s["n"] for s in stats))
	k = constants(n)
	xbb = mean(s["mean"] for s in stats)
	sbar = mean(s["std_dev"] for s in stats)
	return {
		"n": n,
		"cl": xbb,
		"ucl": xbb + k["A3"] * sbar,
		"lcl": xbb - k["A3"] * sbar,
		"r_cl": sbar,
		"r_ucl": k["B4"] * sbar,
		"r_lcl": k["B3"] * sbar,
		"sigma": sbar / k["c4"],
	}


def moving_ranges(values) -> list[float]:
	values = [float(v) for v in values]
	return [abs(b - a) for a, b in pairwise(values)]


def imr_limits(values) -> dict:
	values = [float(v) for v in values]
	if len(values) < 2:
		return {}
	mrs = moving_ranges(values)
	xbar = mean(values)
	mrbar = mean(mrs)
	sigma = mrbar / D2[2]
	return {
		"n": 1,
		"cl": xbar,
		"ucl": xbar + 3 * sigma,
		"lcl": xbar - 3 * sigma,
		"r_cl": mrbar,
		"r_ucl": (1 + 3 * D3[2] / D2[2]) * mrbar,
		"r_lcl": 0.0,
		"sigma": sigma,
	}


def p_limits(defectives, inspected) -> dict:
	"""p chart: centre p-bar and per-point limits (they move with each sample size)."""
	total_d = sum(defectives)
	total_n = sum(inspected)
	if not total_n:
		return {}
	pbar = total_d / total_n
	points = []
	for n in inspected:
		half = 3 * sqrt(pbar * (1 - pbar) / n) if n else 0
		points.append({"ucl": min(1.0, pbar + half), "lcl": max(0.0, pbar - half)})
	avg_n = total_n / len(inspected)
	half = 3 * sqrt(pbar * (1 - pbar) / avg_n)
	return {
		"n": avg_n,
		"cl": pbar,
		"ucl": min(1.0, pbar + half),
		"lcl": max(0.0, pbar - half),
		"points": points,
		"sigma": sqrt(pbar * (1 - pbar) / avg_n),
	}


def limits(chart_type: str, subgroups=None, values=None, defectives=None, inspected=None) -> dict:
	if chart_type == "Xbar-R":
		return xbar_r_limits(subgroups or [])
	if chart_type == "Xbar-S":
		return xbar_s_limits(subgroups or [])
	if chart_type == "I-MR":
		return imr_limits(values or [])
	if chart_type == "p":
		return p_limits(defectives or [], inspected or [])
	raise ValueError(f"Unknown chart type {chart_type!r}")


# ----------------------------------------------------------------------------- run rules


def zones(values, cl: float, sigma: float) -> list[float]:
	"""Each point as a number of sigmas from the centre line."""
	if not sigma:
		return [0.0 for _ in values]
	return [(v - cl) / sigma for v in values]


def run_rules(
	values, cl: float, sigma: float, enabled=(1, 2, 3, 5, 6), ucl=None, lcl=None
) -> list[tuple[int, int]]:
	"""Points that break a rule: [(index of the point that completes the pattern, rule number)].

	sigma is the sigma of the plotted statistic (for an Xbar chart, sigma / sqrt(n)). ucl / lcl, when
	given (p charts), replace cl +- 3 sigma for rule 1, point by point or as one value.
	"""
	values = [float(v) for v in values]
	z = zones(values, cl, sigma)
	found = []

	def flag(i, rule):
		if (i, rule) not in found:
			found.append((i, rule))

	for i, v in enumerate(values):
		if 1 in enabled:
			hi = ucl[i] if isinstance(ucl, list | tuple) else ucl
			lo = lcl[i] if isinstance(lcl, list | tuple) else lcl
			if hi is not None or lo is not None:
				if (hi is not None and v > hi + 1e-12) or (lo is not None and v < lo - 1e-12):
					flag(i, 1)
			elif sigma and abs(z[i]) > 3:
				flag(i, 1)
		if not sigma:
			continue
		if 2 in enabled and i >= 8:
			window = z[i - 8 : i + 1]
			if all(w > 0 for w in window) or all(w < 0 for w in window):
				flag(i, 2)
		if 3 in enabled and i >= 5:
			window = values[i - 5 : i + 1]
			steps = [b - a for a, b in pairwise(window)]
			if all(s > 0 for s in steps) or all(s < 0 for s in steps):
				flag(i, 3)
		if 4 in enabled and i >= 13:
			window = values[i - 13 : i + 1]
			steps = [b - a for a, b in pairwise(window)]
			if all(s != 0 for s in steps) and all(a * b < 0 for a, b in pairwise(steps)):
				flag(i, 4)
		if 5 in enabled and i >= 2:
			window = z[i - 2 : i + 1]
			if (sum(1 for w in window if w > 2) >= 2 and z[i] > 2) or (
				sum(1 for w in window if w < -2) >= 2 and z[i] < -2
			):
				flag(i, 5)
		if 6 in enabled and i >= 4:
			window = z[i - 4 : i + 1]
			if (sum(1 for w in window if w > 1) >= 4 and z[i] > 1) or (
				sum(1 for w in window if w < -1) >= 4 and z[i] < -1
			):
				flag(i, 6)
		if 7 in enabled and i >= 14:
			if all(abs(w) < 1 for w in z[i - 14 : i + 1]):
				flag(i, 7)
		if 8 in enabled and i >= 7:
			window = z[i - 7 : i + 1]
			if all(abs(w) > 1 for w in window) and any(w > 0 for w in window) and any(w < 0 for w in window):
				flag(i, 8)
	return found


# ----------------------------------------------------------------------------- capability


def capability(values, lsl=None, usl=None, sigma_within: float | None = None) -> dict:
	"""Cp, Cpk (within sigma) and Pp, Ppk (overall sigma), plus the expected parts per million outside
	the specification from the normal distribution. One-sided specs give only the k indices."""
	values = [float(v) for v in values]
	out = {
		"mean": mean(values),
		"sigma_overall": stdev(values),
		"sigma_within": sigma_within,
		"n": len(values),
	}
	if len(values) < 2:
		return out
	mu, s_all = out["mean"], out["sigma_overall"]
	s_in = sigma_within or s_all

	def k_index(sigma):
		parts = []
		if usl is not None:
			parts.append((usl - mu) / (3 * sigma))
		if lsl is not None:
			parts.append((mu - lsl) / (3 * sigma))
		return min(parts) if parts else None

	if s_in:
		if usl is not None and lsl is not None:
			out["cp"] = (usl - lsl) / (6 * s_in)
		out["cpk"] = k_index(s_in)
	if s_all:
		if usl is not None and lsl is not None:
			out["pp"] = (usl - lsl) / (6 * s_all)
		out["ppk"] = k_index(s_all)
	if s_in:
		ppm = 0.0
		if usl is not None:
			ppm += (1 - phi((usl - mu) / s_in)) * 1e6
		if lsl is not None:
			ppm += phi((lsl - mu) / s_in) * 1e6
		out["expected_ppm"] = ppm
	out["observed_ppm"] = (
		1e6
		* sum(1 for v in values if (usl is not None and v > usl) or (lsl is not None and v < lsl))
		/ len(values)
	)
	return out


def capability_status(cpk) -> str:
	if cpk is None or not isfinite(cpk):
		return ""
	if cpk >= 1.33:
		return "Capable"
	if cpk >= 1.0:
		return "Marginal"
	return "Not Capable"


def histogram(values, bins: int = 12, lsl=None, usl=None) -> list[dict]:
	"""Equal-width bins spanning the data and the specification limits: [{"from", "to", "count"}]."""
	values = [float(v) for v in values]
	if not values:
		return []
	lo = min([*values, *(x for x in (lsl,) if x is not None)])
	hi = max([*values, *(x for x in (usl,) if x is not None)])
	if hi == lo:
		hi = lo + 1
	width = (hi - lo) / bins
	out = [{"from": lo + i * width, "to": lo + (i + 1) * width, "count": 0} for i in range(bins)]
	for v in values:
		i = min(int((v - lo) / width), bins - 1)
		out[i]["count"] += 1
	return out


def normal_pdf(x: float, mu: float, sigma: float) -> float:
	if not sigma:
		return 0.0
	return exp(-0.5 * ((x - mu) / sigma) ** 2) / (sigma * sqrt(2 * pi))


def gamma_check(n: int) -> float:
	"""c4 straight from the gamma function (used by the tests to check the log-gamma form)."""
	return sqrt(2.0 / (n - 1)) * gamma(n / 2) / gamma((n - 1) / 2)
