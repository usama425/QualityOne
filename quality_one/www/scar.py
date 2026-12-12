import frappe
from frappe import _

from quality_one.utils.settings import brand_name
from quality_one.utils.suppliers import find_scar

no_cache = 1


def get_context(context):
	context.no_cache = 1
	context.brand = brand_name()
	token = frappe.form_dict.token or ""
	scar = find_scar(token)
	context.token = token
	context.scar = None
	context.title = _("Corrective action request")
	if not scar or scar.status == "Cancelled":
		context.reason = _("This link is not valid any more. Ask your contact for a new one.")
		return context
	context.reason = None
	context.title = _("Corrective action request {0}").format(scar.name)
	context.scar = {
		"name": scar.name,
		"status": scar.status,
		"supplier": scar.supplier_name or scar.supplier,
		"item": scar.item_name or scar.item or "",
		"qty_affected": scar.qty_affected,
		"supplier_batch": scar.supplier_batch or "",
		"issued_on": scar.issued_on,
		"response_due": scar.response_due,
		"problem": scar.problem_description or "",
		"requirements": scar.requirements or "",
		"review_comment": scar.review_comment
		if scar.status in ("Sent", "Rejected") and scar.response_round > 1
		else "",
		"answered": scar.status in ("Responded", "Accepted", "Closed"),
		"open": scar.status == "Sent",
		"responder_name": scar.responder_name or "",
	}
	return context
