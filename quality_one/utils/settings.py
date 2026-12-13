"""QualityOne Settings, cached for the request, and a few site-wide helpers."""

from contextlib import contextmanager

import frappe
from frappe import _
from frappe.utils import cint, flt, get_url, getdate, nowdate

SETTINGS = "QualityOne Settings"

# Where the desk lives: /desk from Frappe v16, /app before
DESK = "/desk"


def today():
	"""Today, or the day a simulation (demo data, tests) has set in frappe.flags.quality_one_today."""
	return getdate(frappe.flags.quality_one_today or nowdate())


def get_settings():
	return frappe.get_cached_doc(SETTINGS)


def setting(fieldname: str, default=None):
	value = get_settings().get(fieldname)
	return default if value in (None, "") else value


def setting_int(fieldname: str, default: int = 0) -> int:
	value = get_settings().get(fieldname)
	return default if value in (None, "") else cint(value)


def setting_float(fieldname: str, default: float = 0.0) -> float:
	value = get_settings().get(fieldname)
	return default if value in (None, "") else flt(value)


def require_setting(fieldname: str, label: str):
	value = setting(fieldname)
	if not value:
		frappe.throw(_("Set {0} in {1} first.").format(_(label), settings_link()))
	return value


def get_company() -> str:
	company = setting("company") or frappe.defaults.get_global_default("company")
	if not company:
		frappe.throw(_("Set the Company in {0}.").format(settings_link()))
	return company


def company_currency(company: str | None = None) -> str | None:
	company = company or setting("company") or frappe.defaults.get_global_default("company")
	return frappe.get_cached_value("Company", company, "default_currency") if company else None


def desk_url(path: str = "", full: bool = False) -> str:
	"""A link into the desk, e.g. desk_url("qms-inspection-lot") → /desk/qms-inspection-lot."""
	url = DESK + ("/" + path.lstrip("/") if path else "")
	return get_url(url) if full else url


def form_url(doctype: str, name: str, full: bool = False) -> str:
	return desk_url(f"{frappe.scrub(doctype).replace('_', '-')}/{name}", full=full)


def settings_link() -> str:
	url = desk_url("qualityone-settings")
	label = _("QualityOne Settings")
	return f'<a href="{url}">{label}</a>'


def brand_name() -> str:
	return setting("brand_name") or "QualityOne"


def site_secret() -> str:
	"""Secret for links sent by email: the site's encryption key, never shown anywhere."""
	from frappe.utils.password import get_encryption_key

	return get_encryption_key()


def keep_writes() -> None:
	"""Frappe rolls back the database after GET requests; pages that record something must ask to keep it."""
	frappe.local.flags.commit = True


@contextmanager
def run_as(user: str = "Administrator"):
	"""Do ERPNext work that checks the session user's permissions (returns, stock entries) from a guest page
	or a scheduled job, then switch back."""
	previous = frappe.session.user
	frappe.set_user(user)
	try:
		yield
	finally:
		frappe.set_user(previous)


def _cache() -> dict:
	if not hasattr(frappe.local, "quality_one_cache"):
		frappe.local.quality_one_cache = {}
	return frappe.local.quality_one_cache


def request_cache(key: str) -> dict:
	"""A dict that lives for the current request (or test), for lookups done many times."""
	return _cache().setdefault(key, {})


def clear_cache():
	if hasattr(frappe.local, "quality_one_cache"):
		del frappe.local.quality_one_cache
