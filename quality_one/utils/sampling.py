"""Acceptance sampling by attributes in the style of ISO 2859-1 (ANSI/ASQ Z1.4), with no Frappe imports.

- Sample size code letters come from Table 1 (lot size x inspection level).
- Normal inspection plans come from the single sampling master table (Table 2-A). The table is
  diagonal: one step down in code letter and one step left in AQL give the same acceptance number,
  so it is stored as one sequence plus the arrows ("use the first plan below / above").
- Tightened inspection uses the normal plan one AQL step tighter, and reduced inspection uses the
  sample size two code letters smaller (the Table 2-C sizes) with that letter's normal acceptance
  number. Both are close approximations of Tables 2-B and 2-C; load your own plans where a contract
  asks for the exact tables.
- The switching rules (normal, tightened, reduced, discontinued) follow clause 9 of the standard,
  including the switching score.
"""

from math import comb

AQLS = [
	"0.010", "0.015", "0.025", "0.040", "0.065", "0.10", "0.15", "0.25", "0.40", "0.65",
	"1.0", "1.5", "2.5", "4.0", "6.5", "10", "15", "25", "40", "65",
	"100", "150", "250", "400", "650", "1000",
]  # fmt: skip
LETTERS = "ABCDEFGHJKLMNPQR"
SAMPLE_SIZES = [2, 3, 5, 8, 13, 20, 32, 50, 80, 125, 200, 315, 500, 800, 1250, 2000]
LEVELS = ["S-1", "S-2", "S-3", "S-4", "I", "II", "III"]

# upper bound of each lot size band in Table 1
LOT_BANDS = [8, 15, 25, 50, 90, 150, 280, 500, 1200, 3200, 10000, 35000, 150000, 500000, None]
CODE_TABLE = {
	"S-1": "AAAABBBBCCCCDDD",
	"S-2": "AAABBBCCCDDDEEE",
	"S-3": "AABBCCDDEEFFGGH",
	"S-4": "AABCCDEEFGGHJJK",
	"I": "AABCCDEFGHJKLMN",
	"II": "ABCDEFGHJKLMNPQ",
	"III": "BCDEFGHJKLMNPQR",
}

# Table 2-A along a diagonal d = letter index + AQL index - 14: Ac for each d (Re = Ac + 1).
# "down" and "up" are the arrows of the table.
NORMAL_DIAGONAL = {
	0: 0,
	1: "up",
	2: "down",
	3: 1,
	4: 2,
	5: 3,
	6: 5,
	7: 7,
	8: 10,
	9: 14,
	10: 21,
	11: 30,
	12: 44,
}
SEVERITIES = ("Normal", "Tightened", "Reduced")


def normalise_aql(aql) -> str:
	"""'1', 1.0, '1.00' → '1.0'; raises ValueError for values that are not in the AQL series."""
	try:
		value = float(aql)
	except (TypeError, ValueError):
		raise ValueError(f"Not an AQL: {aql!r}")
	for text in AQLS:
		if abs(float(text) - value) < 1e-9:
			return text
	raise ValueError(f"{aql!r} is not one of the preferred AQL values")


def lot_band(lot_size: int) -> int:
	if lot_size < 2:
		return 0
	for i, upper in enumerate(LOT_BANDS):
		if upper is None or lot_size <= upper:
			return i
	return len(LOT_BANDS) - 1


def code_letter(lot_size: int, level: str = "II") -> str:
	if level not in CODE_TABLE:
		raise ValueError(f"Unknown inspection level {level!r}")
	return CODE_TABLE[level][lot_band(int(lot_size))]


def _normal_cell(letter_index: int, aql_index: int):
	d = letter_index + aql_index - 14
	if d < 0:
		return "down"
	if d > 12:
		return "up"
	return NORMAL_DIAGONAL[d]


def normal_plan(letter: str, aql) -> tuple[str, int, int]:
	"""Follow the arrows of Table 2-A from (letter, AQL) to a plan: (letter used, sample size, Ac)."""
	i = LETTERS.index(letter)
	j = AQLS.index(normalise_aql(aql))
	direction = None
	for _step in range(2 * len(LETTERS)):
		cell = _normal_cell(i, j)
		if isinstance(cell, int):
			return LETTERS[i], SAMPLE_SIZES[i], cell
		# keep following the first arrow met, so "up" then "down" cannot loop
		direction = direction or cell
		i += 1 if direction == "down" else -1
		if i < 0 or i >= len(LETTERS):
			# off the table: turn round once
			direction = "down" if direction == "up" else "up"
			i = max(0, min(len(LETTERS) - 1, i))
	raise ValueError(f"No plan for {letter} at AQL {aql}")


def tighter_acceptance(letter: str, aql) -> int:
	"""The acceptance number at the same sample size one AQL step tighter (for the switching score):
	the cell to the left on the same row, where an arrow counts as zero acceptance."""
	i = LETTERS.index(letter)
	j = AQLS.index(normalise_aql(aql)) - 1
	if j < 0:
		return 0
	cell = _normal_cell(i, j)
	return cell if isinstance(cell, int) else 0


def tighter_aql(aql) -> str | None:
	j = AQLS.index(normalise_aql(aql))
	return AQLS[j - 1] if j > 0 else None


def plan(lot_size: int, level: str = "II", aql="1.0", severity: str = "Normal") -> dict:
	"""The sampling plan for a lot.

	Returns {letter, sample_size, ac, re, inspect_all}. When the sample would be as large as the lot,
	every unit is inspected and the acceptance number stays the same.
	"""
	if severity not in SEVERITIES:
		raise ValueError(f"Unknown severity {severity!r}")
	lot_size = int(lot_size)
	letter = code_letter(lot_size, level)
	if severity == "Tightened":
		use_aql = tighter_aql(aql)
		if use_aql is None:
			# nothing tighter than 0.010: one letter more at the same AQL
			letter = LETTERS[min(LETTERS.index(letter) + 1, len(LETTERS) - 1)]
			use_aql = normalise_aql(aql)
		used, n, ac = normal_plan(letter, use_aql)
	elif severity == "Reduced":
		used, n, ac = normal_plan(letter, aql)
		smaller = LETTERS[max(LETTERS.index(used) - 2, 0)]
		used, n, ac = normal_plan(smaller, aql)
	else:
		used, n, ac = normal_plan(letter, aql)
	inspect_all = n >= lot_size
	return {
		"letter": used,
		"sample_size": min(n, lot_size) if lot_size > 0 else n,
		"ac": ac,
		"re": ac + 1,
		"inspect_all": inspect_all,
	}


def fixed_plan(lot_size: int, sample_size: int, ac: int = 0) -> dict:
	n = max(1, min(int(sample_size or 1), int(lot_size))) if lot_size else int(sample_size or 1)
	return {"letter": "", "sample_size": n, "ac": int(ac), "re": int(ac) + 1, "inspect_all": n >= lot_size}


def percentage_plan(lot_size: int, percent: float, ac: int = 0) -> dict:
	from math import ceil

	n = max(1, ceil(float(lot_size) * float(percent or 0) / 100.0))
	return fixed_plan(lot_size, n, ac)


# ----------------------------------------------------------------------------- operating characteristic


def prob_accept(n: int, ac: int, p: float) -> float:
	"""Binomial probability that a sample of n with fraction defective p shows at most ac defectives."""
	if p <= 0:
		return 1.0
	if p >= 1:
		return 1.0 if ac >= n else 0.0
	return min(1.0, sum(comb(n, k) * p**k * (1 - p) ** (n - k) for k in range(0, min(ac, n) + 1)))


def prob_accept_hypergeometric(lot: int, n: int, ac: int, defectives: int) -> float:
	"""Exact probability for a finite lot holding `defectives` bad units."""
	n = min(n, lot)
	total = comb(lot, n)
	return (
		sum(comb(defectives, k) * comb(lot - defectives, n - k) for k in range(0, min(ac, defectives, n) + 1))
		/ total
	)


def oc_curve(n: int, ac: int, max_p: float | None = None, points: int = 21) -> list[tuple[float, float]]:
	"""Points (percent defective, probability of acceptance) of the OC curve, up to where Pa is about 1%."""
	if max_p is None:
		max_p = 0.01
		while prob_accept(n, ac, max_p) > 0.01 and max_p < 1:
			max_p = min(1.0, max_p * 1.25)
	step = max_p / (points - 1)
	return [(round(100 * k * step, 4), round(prob_accept(n, ac, k * step), 4)) for k in range(points)]


def aoq(n: int, ac: int, p: float, lot_size: int) -> float:
	"""Average outgoing quality (fraction) when rejected lots are screened 100%."""
	if lot_size <= 0:
		return 0.0
	return p * prob_accept(n, ac, p) * max(lot_size - n, 0) / lot_size


def aoql(n: int, ac: int, lot_size: int) -> tuple[float, float]:
	"""(AOQL as a fraction, the incoming quality where it occurs), searched on a fine grid."""
	best, at = 0.0, 0.0
	p = 0.0
	while p <= 0.5:
		value = aoq(n, ac, p, lot_size)
		if value > best:
			best, at = value, p
		p += 0.0005
	return round(best, 6), round(at, 4)


def quality_at(n: int, ac: int, target_pa: float) -> float:
	"""The fraction defective at which Pa equals target_pa (0.95 gives the producer's point, 0.10 the LTPD)."""
	lo, hi = 0.0, 1.0
	for _ in range(60):
		mid = (lo + hi) / 2
		if prob_accept(n, ac, mid) > target_pa:
			lo = mid
		else:
			hi = mid
	return round((lo + hi) / 2, 6)


# ----------------------------------------------------------------------------- lot judgement


def count_defectives(readings: list[dict], classes: dict[str, int]) -> dict[str, int]:
	"""Defective units per class.

	readings: [{"sample_no", "defect_class", "conforming"}]; classes: {"Major": n_major, ...} — the class
	is judged on samples 1..n_class only. A unit with two failed Major characteristics counts once.
	"""
	bad: dict[str, set] = {c: set() for c in classes}
	for r in readings:
		cls = r.get("defect_class")
		if cls not in classes or r.get("conforming", True):
			continue
		if int(r.get("sample_no") or 0) <= classes[cls]:
			bad[cls].add(int(r.get("sample_no") or 0))
	return {c: len(units) for c, units in bad.items()}


def judge(counts: dict[str, int], plans: dict[str, dict], fixed_failures: int = 0) -> tuple[str, list[str]]:
	"""Accept or Reject from the defectives per class against each class plan, plus any failed fixed checks."""
	reasons = []
	for cls, plan_ in plans.items():
		found = counts.get(cls, 0)
		if found >= plan_["re"]:
			reasons.append(f"{cls}: {found} defective (reject at {plan_['re']})")
	if fixed_failures:
		reasons.append(f"{fixed_failures} fixed-sample check(s) failed")
	return ("Reject" if reasons else "Accept"), reasons


# ----------------------------------------------------------------------------- switching rules


def new_state() -> dict:
	return {
		"severity": "Normal",
		"consecutive_accepted": 0,
		"switching_score": 0,
		"rejected_on_tightened": 0,
		"recent": "",
	}


def score_after(score: int, accepted: bool, ac: int, accepted_one_step_tighter: bool) -> int:
	"""ISO 2859-1 9.3.3 switching score under normal inspection.

	Ac 0 or 1: +2 for an accepted lot, otherwise back to 0. Ac 2 or more: +3 when the lot would also
	have been accepted at the next tighter AQL, otherwise back to 0.
	"""
	if ac < 2:
		return score + 2 if accepted else 0
	return score + 3 if accepted and accepted_one_step_tighter else 0


def next_state(
	state: dict,
	accepted: bool,
	ac: int = 0,
	accepted_one_step_tighter: bool = False,
	allow_reduced: bool = False,
	production_steady: bool = True,
	discontinue_after: int = 5,
) -> tuple[dict, str | None]:
	"""Apply one lot result to a switching state. Returns (new state, note about a switch or None)."""
	s = dict(new_state(), **(state or {}))
	s["recent"] = (s.get("recent", "") + ("A" if accepted else "R"))[-10:]
	note = None
	severity = s["severity"]
	if severity == "Discontinued":
		return s, None
	if severity == "Normal":
		s["switching_score"] = score_after(s["switching_score"], accepted, ac, accepted_one_step_tighter)
		s["consecutive_accepted"] = s["consecutive_accepted"] + 1 if accepted else 0
		# 2 rejected among 5 or fewer consecutive lots
		if s["recent"][-5:].count("R") >= 2:
			s.update(severity="Tightened", consecutive_accepted=0, switching_score=0, rejected_on_tightened=0)
			note = "Normal → Tightened: 2 of the last 5 lots were rejected"
		elif allow_reduced and production_steady and s["switching_score"] >= 30:
			s.update(severity="Reduced", consecutive_accepted=0)
			note = "Normal → Reduced: switching score reached 30"
	elif severity == "Tightened":
		if accepted:
			s["consecutive_accepted"] += 1
			if s["consecutive_accepted"] >= 5:
				s.update(
					severity="Normal", consecutive_accepted=0, switching_score=0, rejected_on_tightened=0
				)
				note = "Tightened → Normal: 5 consecutive lots accepted"
		else:
			s["consecutive_accepted"] = 0
			s["rejected_on_tightened"] += 1
			if discontinue_after and s["rejected_on_tightened"] >= discontinue_after:
				s["severity"] = "Discontinued"
				note = f"Tightened → Discontinued: {s['rejected_on_tightened']} lots rejected on tightened inspection"
	elif severity == "Reduced":
		if not accepted or not production_steady:
			s.update(severity="Normal", consecutive_accepted=0, switching_score=0)
			note = (
				"Reduced → Normal: a lot was rejected"
				if not accepted
				else "Reduced → Normal: production irregular"
			)
		else:
			s["consecutive_accepted"] += 1
	return s, note


def resume(state: dict) -> dict:
	"""Corrective action accepted after discontinuation: restart on tightened inspection (9.4)."""
	s = dict(new_state(), **(state or {}))
	s.update(severity="Tightened", consecutive_accepted=0, switching_score=0, rejected_on_tightened=0)
	return s
