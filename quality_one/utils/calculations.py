"""Quality arithmetic with no Frappe imports: conformity, supplier scores, FMEA risk, calibration status,
CAPA progress, nonconformance dispositions, Pareto and ageing."""

import hashlib
import hmac
from datetime import date, timedelta
from math import isfinite

SEVERITY_ORDER = {"Critical": 3, "Major": 2, "Minor": 1}
DISPOSITIONS = ("Use As Is", "Rework", "Scrap", "Return to Supplier", "Sort and Reinspect")
# dispositions that move stock (and so need a warehouse to take it from)
STOCK_DISPOSITIONS = ("Rework", "Scrap", "Return to Supplier")


# ----------------------------------------------------------------------------- conformity


def conforms(value, lsl=None, usl=None) -> bool:
	if value is None:
		return True
	value = float(value)
	if lsl is not None and value < float(lsl) - 1e-12:
		return False
	if usl is not None and value > float(usl) + 1e-12:
		return False
	return True


def limits_of(row) -> tuple:
	"""(lsl, usl) of a plan or result row; has_lsl / has_usl say whether a limit was entered, because a
	Float column is never empty (0 is a real limit)."""
	lsl = float(row.get("lsl") or 0) if row.get("has_lsl") else None
	usl = float(row.get("usl") or 0) if row.get("has_usl") else None
	return lsl, usl


def validate_limits(nominal, lsl=None, usl=None) -> list[str]:
	errors = []
	if lsl is not None and usl is not None and lsl >= usl:
		errors.append("The lower limit must be below the upper limit")
	if nominal is not None and nominal != 0:
		if lsl is not None and nominal < lsl:
			errors.append("The nominal value is below the lower limit")
		if usl is not None and nominal > usl:
			errors.append("The nominal value is above the upper limit")
	return errors


def summarise(values, lsl=None, usl=None) -> dict:
	values = [float(v) for v in values]
	if not values:
		return {
			"measured": 0,
			"mean": 0.0,
			"std_dev": 0.0,
			"min_value": 0.0,
			"max_value": 0.0,
			"nonconforming": 0,
		}
	m = sum(values) / len(values)
	sd = (sum((v - m) ** 2 for v in values) / (len(values) - 1)) ** 0.5 if len(values) > 1 else 0.0
	return {
		"measured": len(values),
		"mean": m,
		"std_dev": sd,
		"min_value": min(values),
		"max_value": max(values),
		"nonconforming": sum(1 for v in values if not conforms(v, lsl, usl)),
	}


def worst_severity(severities) -> str | None:
	known = [s for s in severities if s in SEVERITY_ORDER]
	return max(known, key=SEVERITY_ORDER.get) if known else None


# ----------------------------------------------------------------------------- suppliers


def ppm(rejected: float, received: float) -> float:
	return 1e6 * float(rejected) / float(received) if received else 0.0


def rate(part: float, whole: float) -> float | None:
	return 100.0 * part / whole if whole else None


def ppm_score(value: float, target: float) -> float:
	"""100 at or under the target, falling linearly to 0 at ten times the target."""
	if not target or target <= 0:
		return 100.0 if not value else 0.0
	if value <= target:
		return 100.0
	return max(0.0, 100.0 * (1 - (value - target) / (9 * target)))


def supplier_score(
	ppm_value: float, ppm_target: float, lot_acceptance_pct, scar_on_time_pct
) -> tuple[float, str]:
	"""Weighted quality score (PPM 50%, lot acceptance 30%, SCAR responsiveness 20%) and its grade.

	Parts with no data (no lots, no SCARs) drop out and the others are reweighted.
	"""
	parts = [(ppm_score(ppm_value, ppm_target), 0.5)]
	if lot_acceptance_pct is not None:
		parts.append((float(lot_acceptance_pct), 0.3))
	if scar_on_time_pct is not None:
		parts.append((float(scar_on_time_pct), 0.2))
	weight = sum(w for _s, w in parts)
	score = round(sum(s * w for s, w in parts) / weight, 1)
	return score, grade(score)


def grade(score: float) -> str:
	if score >= 90:
		return "A"
	if score >= 75:
		return "B"
	if score >= 60:
		return "C"
	return "D"


def month_start(day: date) -> date:
	return day.replace(day=1)


def next_month(day: date) -> date:
	return (day.replace(day=28) + timedelta(days=4)).replace(day=1)


# ----------------------------------------------------------------------------- FMEA


def rpn(severity, occurrence, detection) -> int:
	values = [int(severity or 0), int(occurrence or 0), int(detection or 0)]
	if not all(values):
		return 0
	for v in values:
		if not 1 <= v <= 10:
			raise ValueError("Severity, occurrence and detection are rated 1 to 10")
	return values[0] * values[1] * values[2]


def fmea_priority(
	severity, occurrence, detection, rpn_threshold: int = 100, severity_threshold: int = 9
) -> str:
	"""High: severity at or over the threshold with occurrence above 1, or RPN over the threshold.
	Medium: severity 7-8 or RPN over half the threshold. Low otherwise."""
	value = rpn(severity, occurrence, detection)
	if not value:
		return ""
	s, o = int(severity), int(occurrence)
	if (s >= severity_threshold and o > 1) or value >= rpn_threshold:
		return "High"
	if s >= 7 or value >= rpn_threshold / 2:
		return "Medium"
	return "Low"


# ----------------------------------------------------------------------------- calibration


def next_due(last_calibrated: date | None, interval_days: int) -> date | None:
	if not last_calibrated or not interval_days:
		return None
	return last_calibrated + timedelta(days=int(interval_days))


def calibration_status(
	next_due_on: date | None, today: date, warn_days: int = 14, last_result: str | None = None
) -> str:
	if last_result == "Fail":
		return "Failed"
	if not next_due_on:
		return "Not Calibrated"
	if today > next_due_on:
		return "Overdue"
	if (next_due_on - today).days <= warn_days:
		return "Due Soon"
	return "Calibrated"


def gauge_usable(lifecycle: str, status: str) -> bool:
	return lifecycle == "Active" and status in ("Calibrated", "Due Soon")


def point_check(reference: float, reading: float, tolerance: float) -> tuple[float, bool]:
	error = float(reading) - float(reference)
	return error, abs(error) <= abs(float(tolerance)) + 1e-12


def tur(tolerance: float, uncertainty: float) -> float | None:
	"""Test uncertainty ratio: tolerance / uncertainty (4:1 or better is the usual goal)."""
	return abs(tolerance) / abs(uncertainty) if uncertainty else None


# ----------------------------------------------------------------------------- CAPA


CAPA_STAGES = [
	("Open", "D2 Describe the Problem"),
	("Containment", "D3 Contain"),
	("Root Cause", "D4 Find the Root Cause"),
	("Action Plan", "D5 Choose Corrective Actions"),
	("Implementation", "D6 Implement"),
	("Verification", "D7-D8 Prevent and Verify"),
	("Closed", "D8 Closed"),
]


def capa_stage(c: dict) -> tuple[str, str]:
	"""Where a CAPA stands, from what has been filled in.

	c: {problem, containment, containment_verified, root_cause, actions: [{action_type, status}], closed}
	Preventive CAPAs skip containment.
	"""
	if c.get("closed"):
		return CAPA_STAGES[6]
	if not c.get("problem"):
		return CAPA_STAGES[0]
	if c.get("capa_type", "Corrective") == "Corrective" and not (
		c.get("containment") and c.get("containment_verified")
	):
		return CAPA_STAGES[1]
	if not c.get("root_cause"):
		return CAPA_STAGES[2]
	live = [
		a
		for a in c.get("actions") or []
		if a.get("status") != "Cancelled" and a.get("action_type") in ("Corrective", "Preventive")
	]
	if not live:
		return CAPA_STAGES[3]
	if any(a.get("status") != "Done" for a in live):
		return CAPA_STAGES[4]
	return CAPA_STAGES[5]


def can_close_capa(c: dict) -> list[str]:
	problems = []
	stage, _d = capa_stage(dict(c, closed=False))
	if stage != "Verification":
		problems.append(f"The CAPA is still at {stage}")
	open_actions = [a for a in c.get("actions") or [] if a.get("status") == "Open"]
	if open_actions:
		problems.append(f"{len(open_actions)} action(s) are still open")
	if c.get("effectiveness_result") != "Effective":
		problems.append("The effectiveness check has not been recorded as Effective")
	return problems


# ----------------------------------------------------------------------------- nonconformances


def check_dispositions(qty_nonconforming: float, rows: list[dict]) -> list[str]:
	errors = []
	live = [r for r in rows if r.get("status") != "Cancelled"]
	for r in live:
		if r.get("disposition") not in DISPOSITIONS:
			errors.append(f"Unknown disposition {r.get('disposition')!r}")
		if float(r.get("qty") or 0) <= 0:
			errors.append(f"{r.get('disposition')}: the quantity must be positive")
	total = sum(float(r.get("qty") or 0) for r in live)
	if qty_nonconforming and total - float(qty_nonconforming) > 1e-9:
		errors.append(
			f"The dispositions cover {total:g}, more than the {float(qty_nonconforming):g} nonconforming"
		)
	return errors


def disposition_complete(qty_nonconforming: float, rows: list[dict]) -> bool:
	live = [r for r in rows if r.get("status") != "Cancelled"]
	if not live or any(r.get("status") != "Done" for r in live):
		return False
	total = sum(float(r.get("qty") or 0) for r in live)
	return abs(total - float(qty_nonconforming or 0)) < 1e-9 or not qty_nonconforming


def needs_mrb(severity: str, minor_needs_mrb: bool = False) -> bool:
	return severity in ("Critical", "Major") or (minor_needs_mrb and severity == "Minor")


def ncr_cost(rows: list[dict], valuation_rate: float) -> float:
	"""Material written off: scrapped and returned units at valuation rate (returns are refunded, but the
	handling and the replacement delay are still a cost; only scrap counts as material lost)."""
	return round(
		sum(
			float(r.get("qty") or 0)
			for r in rows
			if r.get("disposition") == "Scrap" and r.get("status") != "Cancelled"
		)
		* float(valuation_rate or 0),
		2,
	)


# ----------------------------------------------------------------------------- reporting helpers


def pareto(counts: dict) -> list[dict]:
	"""[{"key", "count", "pct", "cumulative_pct"}], largest first."""
	total = sum(counts.values())
	out, running = [], 0.0
	for key, count in sorted(counts.items(), key=lambda kv: (-kv[1], str(kv[0]))):
		running += count
		out.append(
			{
				"key": key,
				"count": count,
				"pct": 100 * count / total if total else 0.0,
				"cumulative_pct": 100 * running / total if total else 0.0,
			}
		)
	return out


AGE_BUCKETS = [
	(7, "0-7 days"),
	(30, "8-30 days"),
	(60, "31-60 days"),
	(90, "61-90 days"),
	(None, "Over 90 days"),
]


def age_bucket(days: int) -> str:
	for upper, label in AGE_BUCKETS:
		if upper is None or days <= upper:
			return label
	return AGE_BUCKETS[-1][1]


def add_days(day: date, days: int) -> date:
	return day + timedelta(days=int(days or 0))


def safe_round(value, digits: int = 4):
	if value is None:
		return None
	value = float(value)
	return round(value, digits) if isfinite(value) else None


# ----------------------------------------------------------------------------- supplier links


def hash_token(token: str, secret: str) -> str:
	return hmac.new(secret.encode(), token.encode(), hashlib.sha256).hexdigest()


def token_matches(token: str, stored_hash: str, secret: str) -> bool:
	return bool(token and stored_hash) and hmac.compare_digest(hash_token(token, secret), stored_hash)
