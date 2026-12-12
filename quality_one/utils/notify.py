"""Emails and system notifications sent by QualityOne."""

import frappe
from frappe import _
from frappe.utils import add_days, getdate

from quality_one.utils.roles import MANAGER
from quality_one.utils.settings import brand_name, form_url, setting_int, today


def managers() -> list[str]:
	users = frappe.get_all(
		"Has Role", filters={"role": MANAGER, "parenttype": "User"}, pluck="parent", distinct=True
	)
	return [
		u for u in users if u not in ("Administrator", "Guest") and frappe.db.get_value("User", u, "enabled")
	]


def alert(users, subject: str, doctype: str, name: str, message: str = "") -> None:
	"""A bell notification (Notification Log) for each user."""
	for user in dict.fromkeys(u for u in users if u):
		frappe.get_doc(
			{
				"doctype": "Notification Log",
				"subject": subject,
				"for_user": user,
				"type": "Alert",
				"document_type": doctype,
				"document_name": name,
				"email_content": message,
			}
		).insert(ignore_permissions=True)


def send(recipients, subject: str, template: str, args: dict, reference=None, attachments=None) -> None:
	recipients = [r for r in dict.fromkeys(recipients or []) if r]
	if not recipients:
		return
	args = dict(args, brand=brand_name())
	frappe.sendmail(
		recipients=recipients,
		subject=subject,
		template=template,
		args=args,
		reference_doctype=reference[0] if reference else None,
		reference_name=reference[1] if reference else None,
		attachments=attachments,
		delayed=not frappe.flags.in_test,
	)


def ncr_raised(ncr) -> None:
	if ncr.severity not in ("Critical", "Major"):
		return
	alert(
		[*managers(), ncr.owner_user],
		_("{0} nonconformance {1}: {2}").format(_(ncr.severity), ncr.name, ncr.title or ""),
		ncr.doctype,
		ncr.name,
	)


def complaint_response(complaint) -> None:
	attachments = []
	if complaint.capa:
		attachments.append(
			frappe.attach_print(
				"QMS CAPA", complaint.capa, print_format="QMS 8D Report", file_name=f"8D-{complaint.capa}"
			)
		)
	send(
		[complaint.contact_email],
		_("Your complaint {0}: our response").format(complaint.customer_reference or complaint.name),
		"quality_one_complaint_response",
		{"doc": complaint, "link": None},
		reference=(complaint.doctype, complaint.name),
		attachments=attachments,
	)


def link(doctype: str, name: str) -> str:
	return form_url(doctype, name, full=True)


def already_sent(doctype: str, name: str, subject: str) -> bool:
	"""One reminder per document and subject per day."""
	return bool(
		frappe.db.exists(
			"Notification Log",
			{
				"document_type": doctype,
				"document_name": name,
				"subject": subject,
				"creation": [">=", today()],
			},
		)
	)


def capa_reminders() -> int:
	day = getdate(today())
	count = 0
	rows = frappe.db.sql(
		"""select c.name, c.title, c.owner_user as capa_owner, a.owner_user, a.description, a.due_date
		from `tabQMS CAPA Action` a join `tabQMS CAPA` c on c.name = a.parent
		where a.status = 'Open' and a.due_date < %s and c.status not in ('Closed', 'Cancelled')""",
		day,
		as_dict=True,
	)
	for r in rows:
		subject = _("Overdue CAPA action on {0}: {1}").format(r.name, (r.description or "")[:80])
		if not already_sent("QMS CAPA", r.name, subject):
			alert([r.owner_user, r.capa_owner], subject, "QMS CAPA", r.name)
			count += 1
	for c in frappe.get_all(
		"QMS CAPA",
		filters={
			"status": "Verification",
			"effectiveness_due": ["<=", day],
			"effectiveness_result": ["is", "not set"],
		},
		fields=["name", "title", "owner_user"],
	):
		subject = _("Effectiveness check due for CAPA {0}").format(c.name)
		if not already_sent("QMS CAPA", c.name, subject):
			alert([c.owner_user], subject, "QMS CAPA", c.name)
			count += 1
	return count


def complaint_reminders() -> int:
	count = 0
	for c in frappe.get_all(
		"QMS Customer Complaint",
		filters={"status": ["in", ["Open", "Investigating"]], "response_due": ["<", today()]},
		fields=["name", "customer_name", "owner"],
	):
		subject = _("Complaint {0} from {1} is past its response date").format(c.name, c.customer_name)
		if not already_sent("QMS Customer Complaint", c.name, subject):
			alert([*managers(), c.owner], subject, "QMS Customer Complaint", c.name)
			count += 1
	return count


def scar_reminders() -> int:
	count = 0
	for s in frappe.get_all(
		"QMS Supplier Corrective Action",
		filters={"status": "Sent", "response_due": ["<", today()]},
		fields=["name", "supplier_name", "owner"],
	):
		subject = _("{0} has not answered SCAR {1}").format(s.supplier_name, s.name)
		if not already_sent("QMS Supplier Corrective Action", s.name, subject):
			alert([s.owner], subject, "QMS Supplier Corrective Action", s.name)
			count += 1
	return count


def calibration_digest() -> int:
	"""One email per custodian listing their gauges that are due soon, overdue or failed (Mondays)."""
	if getdate(today()).weekday() != 0 and not frappe.flags.in_test:
		return 0
	horizon = add_days(today(), setting_int("calibration_warning_days", 14))
	gauges = frappe.get_all(
		"QMS Gauge",
		filters={"lifecycle": "Active", "next_due": ["<=", horizon]},
		fields=["name", "gauge_name", "custodian", "next_due", "calibration_status", "location"],
		order_by="next_due asc",
	)
	gauges += frappe.get_all(
		"QMS Gauge",
		filters={"lifecycle": "Active", "calibration_status": ["in", ["Failed", "Not Calibrated"]]},
		fields=["name", "gauge_name", "custodian", "next_due", "calibration_status", "location"],
	)
	by_user: dict = {}
	for g in {g.name: g for g in gauges}.values():
		for user in [g.custodian] if g.custodian else managers():
			by_user.setdefault(user, []).append(g)
	for user, rows in by_user.items():
		email = frappe.db.get_value("User", user, "email")
		send(
			[email],
			_("{0} gauge(s) need calibration").format(len(rows)),
			"quality_one_calibration_due",
			{"rows": rows, "link": form_url("QMS Gauge", "", full=True).rstrip("/")},
		)
	return len(by_user)
