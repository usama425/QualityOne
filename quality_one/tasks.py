"""Daily QualityOne work: gauge status, scorecards and reminders."""

import frappe
from frappe.utils import add_days, getdate

from quality_one.utils.settings import setting_int, today


def daily():
	steps = (
		("gauges", refresh_gauges),
		("scorecards", scorecards),
		("capa", remind_capa),
		("complaints", remind_complaints),
		("scars", remind_scars),
		("calibration", remind_calibration),
	)
	for label, step in steps:
		try:
			step()
			if not frappe.flags.in_test:
				frappe.db.commit()
		except Exception:
			if not frappe.flags.in_test:
				frappe.db.rollback()
			frappe.log_error(title=f"QualityOne daily: {label}")
			if frappe.flags.in_test:
				raise


def refresh_gauges():
	from quality_one.utils.calibration import refresh_all

	return refresh_all()


def scorecards():
	from quality_one.utils.suppliers import build_scorecards

	day = getdate(today())
	count = build_scorecards(day)
	if day.day <= 5:
		count += build_scorecards(add_days(day.replace(day=1), -1))
	return count


def remind_capa():
	from quality_one.utils.notify import capa_reminders

	return capa_reminders()


def remind_complaints():
	from quality_one.utils.notify import complaint_reminders

	return complaint_reminders()


def remind_scars():
	from quality_one.utils.notify import scar_reminders

	return scar_reminders()


def remind_calibration():
	from quality_one.utils.notify import calibration_digest

	if setting_int("calibration_warning_days", 14) >= 0:
		return calibration_digest()
