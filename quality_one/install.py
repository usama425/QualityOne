"""Install QualityOne: roles, read access to the ERPNext records quality work links to, starter defect
codes and characteristics, and settings."""

import frappe
from frappe import _

from quality_one.utils.roles import ALL, ROLES
from quality_one.utils.settings import SETTINGS, clear_cache

DEFECT_CODES = [
	("DIM-OOT", "Dimension out of tolerance", "Dimensional", "Major"),
	("DIM-BURR", "Burr or sharp edge", "Dimensional", "Minor"),
	("VIS-SCR", "Scratch or scuff", "Visual", "Minor"),
	("VIS-DENT", "Dent or deformation", "Visual", "Major"),
	("VIS-COR", "Corrosion or rust", "Visual", "Major"),
	("FUN-FAIL", "Fails functional test", "Functional", "Critical"),
	("MAT-WRONG", "Wrong material or grade", "Material", "Critical"),
	("PKG-DMG", "Damaged packaging", "Packaging", "Minor"),
	("LBL-ERR", "Missing or wrong label", "Labelling", "Major"),
	("DOC-MISS", "Missing certificate or documents", "Documentation", "Minor"),
	("CON-FOR", "Foreign matter or contamination", "Contamination", "Critical"),
]
CHARACTERISTICS = [
	("Outer Diameter", "Variable", "Major", "Micrometer", "Micrometer"),
	("Length", "Variable", "Major", "Caliper", "Caliper"),
	("Hardness", "Variable", "Major", "Hardness tester", "Other"),
	("Surface Finish", "Attribute", "Minor", "Visual against the limit sample", ""),
	("Thread Fit", "Attribute", "Critical", "Go/No-Go gauge", "Thread Gauge"),
	("Label and Packaging", "Attribute", "Minor", "Visual", ""),
]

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
	sync_custom_fields()
	create_masters()
	setup_settings()
	frappe.db.commit()
	print(
		_(
			"QualityOne installed. Open QualityOne Settings to pick the company and warehouses, then add inspection plans."
		)
	)


def after_migrate():
	sync_custom_fields()


def sync_custom_fields():
	from quality_one.utils.erpnext import sync_custom_fields as sync

	sync()


def before_uninstall():
	from quality_one.utils.erpnext import get_custom_fields

	for doctype, fields in get_custom_fields().items():
		for field in fields:
			frappe.db.delete("Custom Field", {"dt": doctype, "fieldname": field["fieldname"]})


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


def create_masters():
	for code, name, category, severity in DEFECT_CODES:
		if not frappe.db.exists("QMS Defect Code", code):
			frappe.get_doc(
				{
					"doctype": "QMS Defect Code",
					"code": code,
					"defect_name": name,
					"category": category,
					"default_severity": severity,
				}
			).insert(ignore_permissions=True)
	for name, kind, cls, method, gauge_type in CHARACTERISTICS:
		if not frappe.db.exists("QMS Inspection Characteristic", name):
			frappe.get_doc(
				{
					"doctype": "QMS Inspection Characteristic",
					"characteristic_name": name,
					"characteristic_type": kind,
					"default_class": cls,
					"method": method,
					"gauge_type": gauge_type,
				}
			).insert(ignore_permissions=True)


def setup_settings():
	settings = frappe.get_single(SETTINGS)
	if not settings.company:
		settings.company = frappe.defaults.get_global_default("company") or frappe.db.get_value("Company", {})
	settings.flags.ignore_mandatory = True
	settings.flags.ignore_permissions = True
	settings.save()
	clear_cache()
