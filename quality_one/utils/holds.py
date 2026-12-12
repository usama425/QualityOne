"""Quality holds: stock that must not move until quality says so, and the check that stops it moving."""

import frappe
from frappe import _
from frappe.utils import now_datetime

from quality_one.utils.settings import request_cache, setting_int


def create_hold(
	item: str,
	batch_no: str | None = None,
	warehouse: str | None = None,
	reason: str = "Other",
	qty: float = 0,
	reference_doctype: str | None = None,
	reference_name: str | None = None,
	note: str | None = None,
) -> str:
	existing = frappe.db.get_value(
		"QMS Quality Hold",
		{
			"status": "Active",
			"item": item,
			"batch_no": batch_no or ["is", "not set"],
			"warehouse": warehouse or ["is", "not set"],
			"reference_doctype": reference_doctype or ["is", "not set"],
			"reference_name": reference_name or ["is", "not set"],
		},
	)
	if existing:
		return existing
	hold = frappe.get_doc(
		{
			"doctype": "QMS Quality Hold",
			"item": item,
			"batch_no": batch_no,
			"warehouse": warehouse,
			"reason": reason,
			"qty": qty,
			"reference_doctype": reference_doctype,
			"reference_name": reference_name,
			"note": note,
		}
	)
	hold.insert(ignore_permissions=True)
	return hold.name


def release_hold(name: str | None, note: str | None = None) -> None:
	if not name:
		return
	hold = frappe.get_doc("QMS Quality Hold", name)
	if hold.status == "Released":
		return
	hold.status = "Released"
	hold.released_by = frappe.session.user
	hold.released_on = now_datetime()
	hold.release_note = note
	hold.flags.ignore_permissions = True
	hold.save()


def reactivate_hold(name: str | None, reason: str | None = None, reference=None) -> None:
	if not name:
		return
	hold = frappe.get_doc("QMS Quality Hold", name)
	hold.status = "Active"
	if reason:
		hold.reason = reason
	if reference:
		hold.reference_doctype, hold.reference_name = reference
	hold.released_by = hold.released_on = hold.release_note = None
	hold.flags.ignore_permissions = True
	hold.save()


def set_batch_status(batch_no: str | None, status: str | None = None) -> None:
	"""Show the quality status on the Batch (a custom field), worked out from its holds unless given."""
	if not batch_no or not frappe.db.has_column("Batch", "qms_quality_status"):
		return
	if status is None:
		reasons = frappe.get_all(
			"QMS Quality Hold", filters={"batch_no": batch_no, "status": "Active"}, pluck="reason"
		)
		if not reasons:
			status = "Released" if frappe.db.exists("QMS Quality Hold", {"batch_no": batch_no}) else ""
		elif any(r != "Pending Inspection" for r in reasons):
			status = "Rejected" if "Rejected Lot" in reasons else "On Hold"
		else:
			status = "Pending"
	frappe.db.set_value("Batch", batch_no, "qms_quality_status", status, update_modified=False)


def active_holds(items) -> list:
	cache = request_cache("holds")
	key = tuple(sorted(set(items)))
	if key not in cache:
		cache[key] = frappe.get_all(
			"QMS Quality Hold",
			filters={"status": "Active", "item": ["in", list(key)]},
			fields=["name", "item", "batch_no", "warehouse", "reason"],
		)
	return cache[key]


def matching_holds(holds: list, item: str, batches: list, warehouse: str | None) -> list:
	out = []
	for hold in holds:
		if hold.item != item:
			continue
		if hold.warehouse and warehouse and hold.warehouse != warehouse:
			continue
		if hold.batch_no and hold.batch_no not in batches:
			continue
		out.append(hold)
	return out


def row_batches(row) -> list[str]:
	"""Batches of a stock row: the batch field, or the entries of its serial and batch bundle (v15+)."""
	batches = [row.get("batch_no")] if row.get("batch_no") else []
	bundle = row.get("serial_and_batch_bundle")
	if bundle and frappe.db.exists("DocType", "Serial and Batch Entry"):
		batches += frappe.get_all(
			"Serial and Batch Entry", filters={"parent": bundle, "batch_no": ["is", "set"]}, pluck="batch_no"
		)
	return list(dict.fromkeys(batches))


def outgoing_rows(doc) -> list[tuple]:
	"""(row, source warehouse) for every row of a stock document that takes stock out."""
	if doc.doctype == "Stock Entry":
		return [(row, row.s_warehouse) for row in doc.items if row.s_warehouse]
	if doc.doctype == "Delivery Note":
		return [] if doc.is_return else [(row, row.warehouse) for row in doc.items]
	if doc.doctype == "Sales Invoice":
		if doc.is_return or not doc.update_stock:
			return []
		return [(row, row.warehouse) for row in doc.items]
	return []


def check_stock_doc(doc, method=None):
	"""validate hook: refuse to move stock that is on a quality hold, unless the document is a disposition
	made by QualityOne (it carries the nonconformance)."""
	if not setting_int("enforce_holds", 1) or frappe.flags.quality_one_release:
		return
	if doc.get("qms_nonconformance"):
		return
	rows = outgoing_rows(doc)
	if not rows:
		return
	holds = active_holds([row.item_code for row, _w in rows])
	if not holds:
		return
	blocked = []
	for row, warehouse in rows:
		for hold in matching_holds(holds, row.item_code, row_batches(row), warehouse):
			blocked.append(
				_("Row {0}: {1}{2} is on quality hold {3} ({4})").format(
					row.idx,
					row.item_code,
					f" / {hold.batch_no}" if hold.batch_no else "",
					hold.name,
					_(hold.reason),
				)
			)
	if blocked:
		frappe.throw(
			"<br>".join(blocked) + "<br><br>" + _("Release the hold or finish the nonconformance first."),
			title=_("Stock on Quality Hold"),
		)
