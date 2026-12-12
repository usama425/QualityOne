"""Supplier quality: SCARs with a response link for the supplier, suspensions, the approved supplier list
and monthly scorecards."""

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, get_url, getdate, now_datetime

from quality_one.utils.calculations import hash_token, month_start, next_month, ppm, rate, supplier_score
from quality_one.utils.settings import setting_float, setting_int, site_secret, today

OPEN_SCAR = ("Sent", "Responded", "Rejected")


def supplier_email(supplier: str) -> str | None:
	email = frappe.db.get_value("Supplier", supplier, "email_id")
	if email:
		return email
	contact = frappe.db.sql(
		"""select c.email_id from `tabContact` c join `tabDynamic Link` l on l.parent = c.name
		where l.link_doctype = 'Supplier' and l.link_name = %s and ifnull(c.email_id, '') != ''
		order by c.is_primary_contact desc limit 1""",
		supplier,
	)
	return contact[0][0] if contact else None


def create_scar(ncr) -> str:
	scar = frappe.get_doc(
		{
			"doctype": "QMS Supplier Corrective Action",
			"supplier": ncr.supplier,
			"contact_email": supplier_email(ncr.supplier),
			"item": ncr.item,
			"nonconformance": ncr.name,
			"qty_affected": ncr.qty_nonconforming,
			"supplier_batch": ncr.batch_no,
			"problem_description": ncr.description or ncr.title,
			"response_due": add_days(today(), setting_int("scar_response_days", 14)),
		}
	)
	scar.insert(ignore_permissions=True)
	return scar.name


def scar_link(token: str) -> str:
	return get_url(f"/scar/{token}")


def send_scar(scar) -> str:
	"""(Re)send the response link: a fresh token each round, only its hash is stored."""
	if not scar.contact_email:
		frappe.throw(_("Set the supplier contact email first."))
	if scar.status not in ("Draft", "Rejected", "Sent"):
		frappe.throw(_("The SCAR is {0}.").format(_(scar.status)))
	token = frappe.generate_hash(length=40)
	scar.token_hash = hash_token(token, site_secret())
	if scar.status == "Draft":
		scar.issued_on = today()
	if scar.status in ("Draft", "Rejected"):
		scar.response_round = cint(scar.response_round) + 1
	if not scar.response_due or getdate(scar.response_due) < getdate(today()):
		scar.response_due = add_days(today(), setting_int("scar_response_days", 14))
	scar.status = "Sent"
	scar.last_sent_on = now_datetime()
	scar.flags.ignore_permissions = True
	scar.save()
	from quality_one.utils.notify import send

	send(
		[scar.contact_email],
		_("Corrective action request {0}").format(scar.name),
		"quality_one_scar_request",
		{"doc": scar, "link": scar_link(token)},
		reference=(scar.doctype, scar.name),
	)
	if frappe.flags.quality_one_links is not None:
		frappe.flags.quality_one_links[scar.name] = token
	return token


def find_scar(token: str | None):
	if not token or len(token) < 20:
		return None
	name = frappe.db.get_value(
		"QMS Supplier Corrective Action", {"token_hash": hash_token(token, site_secret())}
	)
	return frappe.get_doc("QMS Supplier Corrective Action", name) if name else None


RESPONSE_FIELDS = (
	"containment_response",
	"root_cause_response",
	"corrective_action_response",
	"preventive_action_response",
	"implementation_date",
	"responder_name",
)


def respond(token: str, data: dict) -> dict:
	scar = find_scar(token)
	if not scar:
		return {"ok": False, "message": _("This link is not valid any more.")}
	if scar.status != "Sent":
		return {
			"ok": False,
			"message": _("This request is {0}; no answer is needed now.").format(_(scar.status)),
		}
	missing = [
		_(label)
		for field, label in (
			("containment_response", "Containment"),
			("root_cause_response", "Root cause"),
			("corrective_action_response", "Corrective action"),
			("responder_name", "Your name"),
		)
		if not (data.get(field) or "").strip()
	]
	if missing:
		return {"ok": False, "message": _("Please fill in: {0}.").format(", ".join(missing))}
	for field in RESPONSE_FIELDS:
		value = data.get(field)
		if field == "implementation_date":
			value = getdate(value) if value else None
		else:
			value = (value or "").strip()[:5000]
		scar.set(field, value)
	scar.responded_on = now_datetime()
	scar.on_time = 1 if getdate(scar.responded_on) <= getdate(scar.response_due or today()) else 0
	scar.status = "Responded"
	scar.flags.ignore_permissions = True
	scar.save()
	scar.add_comment("Comment", _("Answered by {0} through the supplier link").format(scar.responder_name))
	from quality_one.utils.notify import alert, managers

	alert(
		[*managers(), scar.owner],
		_("{0} answered SCAR {1}").format(scar.supplier_name or scar.supplier, scar.name),
		scar.doctype,
		scar.name,
	)
	return {"ok": True}


def review(scar, accept: bool, comment: str | None = None) -> None:
	if scar.status != "Responded":
		frappe.throw(_("Only answered SCARs can be reviewed."))
	if not accept and not comment:
		frappe.throw(_("Tell the supplier what is missing."))
	scar.review_comment = comment
	scar.reviewed_by = frappe.session.user
	scar.reviewed_on = today()
	scar.status = "Accepted" if accept else "Rejected"
	if accept and not scar.verification_due:
		scar.verification_due = add_days(scar.implementation_date or today(), 30)
	scar.save()
	if not accept:
		send_scar(scar)


def close_scar(scar) -> None:
	if scar.status != "Accepted":
		frappe.throw(_("Accept the supplier's answer first."))
	if scar.verified_effective != "Yes":
		frappe.throw(_("Verify that the corrective action worked (Verified Effective = Yes) before closing."))
	scar.status = "Closed"
	scar.closed_on = today()
	scar.save()


def discontinue_supplier(lot, note: str) -> None:
	"""ISO 2859-1 discontinuation: suspend the supplier for the item and ask for corrective action."""
	name = frappe.db.get_value("QMS Approved Supplier", {"supplier": lot.supplier, "item": lot.item})
	doc = frappe.get_doc("QMS Approved Supplier", name) if name else frappe.new_doc("QMS Approved Supplier")
	doc.update({"supplier": lot.supplier, "item": lot.item, "status": "Suspended", "status_reason": note})
	doc.flags.ignore_permissions = True
	doc.save()
	if lot.nonconformance:
		ncr = frappe.get_doc("QMS Nonconformance", lot.nonconformance)
		if not ncr.scar:
			ncr.db_set("scar", create_scar(ncr))
	from quality_one.utils.notify import alert, managers

	alert(
		managers(),
		_("{0} suspended for {1}: {2}").format(lot.supplier, lot.item, note),
		doc.doctype,
		doc.name,
	)


# ----------------------------------------------------------------------------- scorecards


def month_figures(supplier: str, start, end) -> dict:
	lots = frappe.db.sql(
		"""select count(*) as lots, sum(status = 'Accepted') as accepted,
			sum(case when status = 'Rejected' then lot_qty else 0 end) as rejected_qty
		from `tabQMS Inspection Lot`
		where docstatus = 1 and stage = 'Incoming' and supplier = %s and inspection_date >= %s and inspection_date < %s
			and ifnull(reinspection_of, '') = ''""",
		(supplier, start, end),
		as_dict=True,
	)[0]
	received = frappe.db.sql(
		"""select sum(i.stock_qty) as received, sum(i.rejected_qty * i.conversion_factor) as rejected_at_receipt
		from `tabPurchase Receipt Item` i join `tabPurchase Receipt` p on p.name = i.parent
		where p.docstatus = 1 and p.is_return = 0 and p.supplier = %s and p.posting_date >= %s and p.posting_date < %s""",
		(supplier, start, end),
		as_dict=True,
	)[0]
	ncrs = frappe.db.count(
		"QMS Nonconformance",
		{
			"supplier": supplier,
			"reported_on": ["between", [start, add_days(end, -1)]],
			"status": ["!=", "Cancelled"],
		},
	)
	scars = frappe.db.sql(
		"""select count(*) as due, sum(on_time = 1 and responded_on is not null) as on_time
		from `tabQMS Supplier Corrective Action`
		where supplier = %s and response_due >= %s and response_due < %s and status not in ('Draft', 'Cancelled')""",
		(supplier, start, end),
		as_dict=True,
	)[0]
	lots_n = cint(lots.lots)
	accepted = cint(lots.accepted)
	rejected = flt(lots.rejected_qty) + flt(received.rejected_at_receipt)
	received_qty = flt(received.received) + flt(received.rejected_at_receipt)
	return {
		"lots_inspected": lots_n,
		"lots_accepted": accepted,
		"lot_acceptance": rate(accepted, lots_n),
		"received_qty": received_qty,
		"rejected_qty": rejected,
		"ppm": ppm(rejected, received_qty),
		"ncr_count": ncrs,
		"scars_issued": cint(scars.due),
		"scars_on_time": cint(scars.on_time),
		"responsiveness": rate(cint(scars.on_time), cint(scars.due)),
	}


def suppliers_active(start, end) -> list[str]:
	names = set(
		frappe.get_all(
			"QMS Inspection Lot",
			filters={
				"docstatus": 1,
				"stage": "Incoming",
				"supplier": ["is", "set"],
				"inspection_date": ["between", [start, add_days(end, -1)]],
			},
			pluck="supplier",
		)
	)
	names |= set(
		frappe.get_all(
			"QMS Supplier Corrective Action",
			filters={
				"response_due": ["between", [start, add_days(end, -1)]],
				"status": ["not in", ["Draft", "Cancelled"]],
			},
			pluck="supplier",
		)
	)
	return sorted(names)


def build_scorecards(day=None) -> int:
	start = month_start(getdate(day or today()))
	end = next_month(start)
	count = 0
	for supplier in suppliers_active(start, end):
		f = month_figures(supplier, start, end)
		score, grade = supplier_score(
			f["ppm"], setting_float("ppm_target", 500), f["lot_acceptance"], f["responsiveness"]
		)
		name = frappe.db.get_value("QMS Supplier Scorecard", {"supplier": supplier, "period": start})
		doc = (
			frappe.get_doc("QMS Supplier Scorecard", name)
			if name
			else frappe.new_doc("QMS Supplier Scorecard")
		)
		doc.update(
			dict(
				f,
				supplier=supplier,
				period=start,
				score=score,
				grade=grade,
				lot_acceptance=f["lot_acceptance"] or 0,
				responsiveness=f["responsiveness"] or 0,
				computed_on=now_datetime(),
			)
		)
		doc.flags.ignore_permissions = True
		doc.save()
		for approval in frappe.get_all("QMS Approved Supplier", filters={"supplier": supplier}, pluck="name"):
			frappe.db.set_value(
				"QMS Approved Supplier",
				approval,
				{"last_grade": grade, "last_score": score, "last_ppm": f["ppm"]},
				update_modified=False,
			)
		count += 1
	return count
