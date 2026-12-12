"""Emails and system notifications sent by QualityOne."""

import frappe
from frappe import _

from quality_one.utils.roles import MANAGER
from quality_one.utils.settings import brand_name, form_url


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
