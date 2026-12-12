"""QualityOne roles and the checks every endpoint makes."""

import frappe
from frappe import _

MANAGER = "QMS Manager"
ENGINEER = "QMS Engineer"
INSPECTOR = "QMS Inspector"
AUDITOR = "QMS Auditor"
STAFF = (MANAGER, ENGINEER, INSPECTOR)
ALL = (*STAFF, AUDITOR)

# (role, desk access)
ROLES = [(MANAGER, 1), (ENGINEER, 1), (INSPECTOR, 1), (AUDITOR, 1)]


def roles(user: str | None = None) -> set[str]:
	return set(frappe.get_roles(user or frappe.session.user))


def has_any(*wanted, user: str | None = None) -> bool:
	mine = roles(user)
	return "System Manager" in mine or bool(mine & set(wanted))


def is_manager(user: str | None = None) -> bool:
	return has_any(MANAGER, user=user)


def is_engineer(user: str | None = None) -> bool:
	return has_any(MANAGER, ENGINEER, user=user)


def is_staff(user: str | None = None) -> bool:
	return has_any(*STAFF, user=user)


def require(*wanted) -> None:
	if not has_any(*wanted):
		frappe.throw(
			_("You need one of these roles: {0}.").format(", ".join(_(r) for r in wanted)),
			frappe.PermissionError,
		)


def require_staff() -> None:
	require(*STAFF)


def require_engineer() -> None:
	require(MANAGER, ENGINEER)


def require_manager() -> None:
	require(MANAGER)


def has_app_permission() -> bool:
	return has_any(*ALL)
