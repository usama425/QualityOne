"""CAPA (8D): creating them from NCRs and complaints, action ToDos, stage tracking, recurrence and closing."""

import frappe
from frappe import _
from frappe.utils import add_days, getdate, strip_html

from quality_one.utils.calculations import can_close_capa, capa_stage
from quality_one.utils.settings import setting_int, today

LINKS = (
	"nonconformance",
	"customer_complaint",
	"scar",
	"spc_signal",
	"item",
	"supplier",
	"customer",
	"defect_code",
)


def create_capa(
	title: str,
	source: str,
	problem: str | None = None,
	priority: str = "Medium",
	owner: str | None = None,
	**links,
) -> str:
	owner = owner or frappe.session.user
	if owner in ("Guest",):
		owner = "Administrator"
	doc = frappe.get_doc(
		{
			"doctype": "QMS CAPA",
			"title": (title or source)[:140],
			"source": source,
			"priority": priority,
			"owner_user": owner,
			"target_date": add_days(today(), 30 if priority != "High" else 14),
			"problem_statement": (problem or "")[:2000] or None,
			"team": [{"user": owner, "team_role": "Leader"}],
			**{k: v for k, v in links.items() if k in LINKS and v},
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def as_dict(capa) -> dict:
	return {
		"capa_type": capa.capa_type,
		"problem": strip_html(capa.problem_statement or "").strip(),
		"containment": (capa.containment or "").strip(),
		"containment_verified": capa.containment_verified,
		"root_cause": (capa.root_cause or "").strip(),
		"actions": [{"action_type": a.action_type, "status": a.status} for a in capa.actions],
		"effectiveness_result": capa.effectiveness_result,
		"closed": capa.status == "Closed",
	}


def refresh(capa) -> None:
	"""Stage, implementation and effectiveness dates and recurrences, from what has been filled in."""
	for a in capa.actions:
		if a.status == "Done" and not a.completed_on:
			a.completed_on = today()
		elif a.status != "Done":
			a.completed_on = None
	if capa.status not in ("Closed", "Cancelled"):
		capa.status, capa.discipline = capa_stage(as_dict(capa))
	live = [
		a for a in capa.actions if a.status != "Cancelled" and a.action_type in ("Corrective", "Preventive")
	]
	if live and all(a.status == "Done" for a in live):
		if not capa.implemented_on:
			capa.implemented_on = max(getdate(a.completed_on) for a in live)
		if not capa.effectiveness_due:
			capa.effectiveness_due = add_days(capa.implemented_on, setting_int("effectiveness_days", 90))
	else:
		capa.implemented_on = None
	capa.recurrence_count = recurrences(capa)
	if capa.effectiveness_result and not capa.verified_by:
		capa.verified_by = frappe.session.user
		capa.verified_on = today()
	elif not capa.effectiveness_result:
		capa.verified_by = capa.verified_on = None


def recurrences(capa) -> int:
	"""Nonconformances of the same item (and defect, when set) reported after the actions were done."""
	if not capa.item or not capa.implemented_on:
		return 0
	params = {"item": capa.item, "since": capa.implemented_on, "own": capa.nonconformance or ""}
	condition = ""
	if capa.defect_code:
		condition = """ and exists (select 1 from `tabQMS NCR Defect` d where d.parent = n.name
			and d.parenttype = 'QMS Nonconformance' and d.defect_code = %(code)s)"""
		params["code"] = capa.defect_code
	return frappe.db.sql(
		f"""select count(*) from `tabQMS Nonconformance` n
		where n.item = %(item)s and n.reported_on > %(since)s and n.name != %(own)s and n.status != 'Cancelled'{condition}""",
		params,
	)[0][0]


def sync_actions(capa) -> None:
	"""One open ToDo per open action, assigned to its owner; closed when the action is done."""
	for a in capa.actions:
		if a.todo and frappe.db.exists("ToDo", a.todo):
			status = frappe.db.get_value("ToDo", a.todo, "status")
			wanted = "Open" if a.status == "Open" else ("Closed" if a.status == "Done" else "Cancelled")
			if status != wanted:
				frappe.db.set_value("ToDo", a.todo, "status", wanted)
			continue
		if a.status != "Open" or not a.owner_user:
			continue
		todo = frappe.get_doc(
			{
				"doctype": "ToDo",
				"allocated_to": a.owner_user,
				"reference_type": capa.doctype,
				"reference_name": capa.name,
				"description": _("CAPA {0} ({1}): {2}").format(capa.name, _(a.action_type), a.description),
				"date": a.due_date,
				"priority": "High" if capa.priority == "High" else "Medium",
				"assigned_by": frappe.session.user,
			}
		)
		todo.insert(ignore_permissions=True)
		a.db_set("todo", todo.name, update_modified=False)


def link_back(capa) -> None:
	for doctype, field in (
		("QMS Nonconformance", capa.nonconformance),
		("QMS Customer Complaint", capa.customer_complaint),
	):
		if field and frappe.db.exists(doctype, field) and not frappe.db.get_value(doctype, field, "capa"):
			frappe.db.set_value(doctype, field, "capa", capa.name, update_modified=False)
	if capa.spc_signal and frappe.db.exists("QMS SPC Signal", capa.spc_signal):
		if frappe.db.get_value("QMS SPC Signal", capa.spc_signal, "status") == "Open":
			frappe.db.set_value("QMS SPC Signal", capa.spc_signal, "status", "Investigating")


def close(capa, note: str | None = None) -> None:
	problems = can_close_capa(as_dict(capa))
	if problems:
		frappe.throw(_("The CAPA cannot be closed: {0}.").format("; ".join(_(p) for p in problems)))
	capa.status = "Closed"
	capa.discipline = "D8 Closed"
	capa.closed_on = today()
	if note:
		capa.closure_note = note
	capa.save()
