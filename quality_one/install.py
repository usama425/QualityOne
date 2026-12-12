"""Install QualityOne: roles and read access to the ERPNext records quality work links to."""

import frappe
from frappe import _

from quality_one.utils.roles import ALL, ROLES
from quality_one.utils.settings import clear_cache

# ERPNext documents our roles must read for desk links, lots and dispositions
READ_ACCESS = [
	"Item",
	"Item Group",
	"UOM",
	"Batch",
	"Warehouse",
	"Supplier",
	"Customer",
	"Company",
	"Currency",
	"Operation",
	"Workstation",
	"Work Order",
	"Job Card",
	"Purchase Receipt",
	"Delivery Note",
	"Stock Entry",
	"Sales Invoice",
]


def after_install():
	create_roles()
	frappe.db.commit()
	print(_("QualityOne installed."))


def after_migrate():
	pass


def before_uninstall():
	pass


def before_tests():
	frappe.clear_cache()
	after_install()


def create_roles():
	from frappe.permissions import add_permission

	for role, desk_access in ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": desk_access}).insert(
				ignore_permissions=True
			)
	for doctype in READ_ACCESS:
		if not frappe.db.exists("DocType", doctype):
			continue
		for role in ALL:
			if not frappe.db.exists(
				"Custom DocPerm", {"parent": doctype, "role": role}
			) and not frappe.db.exists("DocPerm", {"parent": doctype, "role": role}):
				add_permission(doctype, role, 0)
	clear_cache()
