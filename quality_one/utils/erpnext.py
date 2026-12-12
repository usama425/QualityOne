"""ERPNext side of QualityOne: custom fields, the document events that create inspection lots, delivery
and purchase checks, and the stock entries, returns and credit notes that dispositions make."""

import frappe
from frappe import _
from frappe.utils import flt, getdate

from quality_one.utils.holds import row_batches
from quality_one.utils.inspection import create_lot
from quality_one.utils.plans import find_plan
from quality_one.utils.settings import get_company, setting, setting_int, today

STATUS_FIELD = "qms_inspection_status"
STATUS_OPTIONS = "\nPending\nAccepted\nRejected\nPartly Rejected"


def get_custom_fields() -> dict:
	status = {
		"fieldname": STATUS_FIELD,
		"label": "Quality Inspection",
		"fieldtype": "Select",
		"options": STATUS_OPTIONS,
		"read_only": 1,
		"allow_on_submit": 1,
		"no_copy": 1,
		"print_hide": 1,
		"in_standard_filter": 1,
	}
	ncr_link = {
		"fieldname": "qms_nonconformance",
		"label": "Nonconformance",
		"fieldtype": "Link",
		"options": "QMS Nonconformance",
		"read_only": 1,
		"no_copy": 1,
		"print_hide": 1,
	}
	return {
		"Item": [
			{
				"fieldname": "qms_requires_approved_supplier",
				"label": "Approved Supplier Required",
				"fieldtype": "Check",
				"insert_after": "inspection_required_before_delivery",
				"description": "Purchase orders for this item need a supplier on the QualityOne approved supplier list.",
			}
		],
		"Batch": [
			{
				"fieldname": "qms_quality_status",
				"label": "Quality Status",
				"fieldtype": "Select",
				"options": "\nPending\nReleased\nRejected\nOn Hold",
				"insert_after": "item",
				"read_only": 1,
				"no_copy": 1,
				"in_list_view": 1,
				"in_standard_filter": 1,
			}
		],
		"Purchase Receipt": [dict(status, insert_after="status"), dict(ncr_link, insert_after=STATUS_FIELD)],
		"Delivery Note": [dict(status, insert_after="status")],
		"Stock Entry": [
			dict(status, insert_after="stock_entry_type"),
			dict(ncr_link, insert_after=STATUS_FIELD),
		],
		"Sales Invoice": [
			{
				"fieldname": "qms_customer_complaint",
				"label": "Customer Complaint",
				"fieldtype": "Link",
				"options": "QMS Customer Complaint",
				"insert_after": "return_against",
				"read_only": 1,
				"no_copy": 1,
				"print_hide": 1,
			}
		],
	}


def sync_custom_fields():
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	fields = {dt: f for dt, f in get_custom_fields().items() if frappe.db.exists("DocType", dt)}
	create_custom_fields(fields, ignore_validate=True, update=True)


# ----------------------------------------------------------------------------- helpers


def batch_quantities(row, qty: float) -> list[tuple]:
	"""[(batch, stock qty)] of a received or produced row; [(None, qty)] for items without batches."""
	bundle = row.get("serial_and_batch_bundle")
	if bundle and frappe.db.exists("DocType", "Serial and Batch Entry"):
		entries = frappe.get_all(
			"Serial and Batch Entry",
			filters={"parent": bundle, "batch_no": ["is", "set"]},
			fields=["batch_no", "qty"],
		)
		grouped: dict = {}
		for e in entries:
			grouped[e.batch_no] = grouped.get(e.batch_no, 0) + abs(flt(e.qty))
		if grouped:
			return list(grouped.items())
	if row.get("batch_no"):
		return [(row.batch_no, qty)]
	return [(None, qty)]


def stock_qty(row) -> float:
	return (
		flt(row.get("stock_qty"))
		or flt(row.get("transfer_qty"))
		or flt(row.qty) * flt(row.get("conversion_factor") or 1)
	)


def lots_for(doctype: str, name: str, docstatus=None) -> list:
	filters = {"reference_doctype": doctype, "reference_name": name}
	if docstatus is not None:
		filters["docstatus"] = docstatus
	return frappe.get_all(
		"QMS Inspection Lot", filters=filters, fields=["name", "docstatus", "status", "reference_row"]
	)


def delete_draft_lots(doctype: str, name: str, rows: set | None = None) -> int:
	count = 0
	for lot in lots_for(doctype, name, docstatus=0):
		if rows is not None and lot.reference_row in rows:
			continue
		frappe.delete_doc("QMS Inspection Lot", lot.name, ignore_permissions=True, force=True)
		count += 1
	return count


def set_status(doctype: str, name: str, status: str) -> None:
	if frappe.db.has_column(doctype, STATUS_FIELD):
		frappe.db.set_value(doctype, name, STATUS_FIELD, status, update_modified=False)


def update_reference_status(lot) -> None:
	if (
		lot.reference_doctype not in ("Purchase Receipt", "Delivery Note", "Stock Entry")
		or not lot.reference_name
	):
		return
	lots = [x for x in lots_for(lot.reference_doctype, lot.reference_name) if x.docstatus < 2]
	if not lots:
		status = ""
	elif any(x.docstatus == 0 for x in lots):
		status = "Pending"
	elif all(x.status == "Accepted" for x in lots):
		status = "Accepted"
	elif all(x.status == "Rejected" for x in lots):
		status = "Rejected"
	else:
		status = "Partly Rejected"
	set_status(lot.reference_doctype, lot.reference_name, status)


def allow_cancel(doc) -> None:
	"""Decided lots stay as records of what was inspected; they must not stop the source document from
	being cancelled (Frappe checks links after on_cancel, where ERPNext sets its own list)."""
	ignored = list(doc.get("ignore_linked_doctypes") or [])
	for doctype in ("QMS Inspection Lot", "QMS Quality Hold"):
		if doctype not in ignored:
			ignored.append(doctype)
	doc.ignore_linked_doctypes = tuple(ignored)


def announce(count: int) -> None:
	if count:
		frappe.msgprint(_("{0} inspection lot(s) created.").format(count), alert=True, indicator="blue")


# ----------------------------------------------------------------------------- incoming


def on_purchase_receipt_submit(doc, method=None):
	if doc.is_return:
		if doc.get("qms_nonconformance"):
			from quality_one.utils.nonconformance import disposition_document_changed

			disposition_document_changed(doc, submitted=True)
		return
	if not setting_int("lots_on_purchase_receipt", 1):
		return
	count = 0
	for row in doc.items:
		qty = stock_qty(row)
		if qty <= 0:
			continue
		plan = find_plan(row.item_code, "Incoming", doc.supplier)
		if not plan:
			continue
		for batch, batch_qty in batch_quantities(row, qty):
			if create_lot(
				row.item_code,
				"Incoming",
				batch_qty,
				plan=plan,
				supplier=doc.supplier,
				batch_no=batch,
				warehouse=row.warehouse,
				uom=row.stock_uom,
				reference=("Purchase Receipt", doc.name, row.name),
			):
				count += 1
	if count:
		set_status("Purchase Receipt", doc.name, "Pending")
	announce(count)


def on_purchase_receipt_cancel(doc, method=None):
	allow_cancel(doc)
	if doc.is_return and doc.get("qms_nonconformance"):
		from quality_one.utils.nonconformance import disposition_document_changed

		disposition_document_changed(doc, submitted=False)
	delete_draft_lots("Purchase Receipt", doc.name)


# ----------------------------------------------------------------------------- production


def on_stock_entry_submit(doc, method=None):
	if doc.get("qms_nonconformance"):
		from quality_one.utils.nonconformance import disposition_document_changed

		disposition_document_changed(doc, submitted=True)
		return
	if doc.purpose != "Manufacture" or not setting_int("lots_on_manufacture", 1):
		return
	count = 0
	for row in doc.items:
		if not row.get("is_finished_item") or not row.t_warehouse:
			continue
		plan = find_plan(row.item_code, "Final")
		if not plan:
			continue
		for batch, batch_qty in batch_quantities(row, stock_qty(row)):
			if create_lot(
				row.item_code,
				"Final",
				batch_qty,
				plan=plan,
				batch_no=batch,
				warehouse=row.t_warehouse,
				uom=row.stock_uom,
				reference=("Stock Entry", doc.name, row.name),
				work_order=doc.get("work_order"),
			):
				count += 1
	if count:
		set_status("Stock Entry", doc.name, "Pending")
	announce(count)


def on_stock_entry_cancel(doc, method=None):
	allow_cancel(doc)
	if doc.get("qms_nonconformance"):
		from quality_one.utils.nonconformance import disposition_document_changed

		disposition_document_changed(doc, submitted=False)
	delete_draft_lots("Stock Entry", doc.name)


def on_job_card_submit(doc, method=None):
	if not setting_int("lots_on_job_card", 1):
		return
	qty = flt(doc.get("total_completed_qty")) or flt(doc.get("for_quantity"))
	plan = find_plan(doc.production_item, "In-Process", operation=doc.operation)
	if not plan or qty <= 0:
		return
	lot = create_lot(
		doc.production_item,
		"In-Process",
		qty,
		plan=plan,
		reference=("Job Card", doc.name, None),
		work_order=doc.work_order,
		operation=doc.operation,
		batch_no=doc.get("batch_no"),
	)
	announce(1 if lot else 0)


def on_job_card_cancel(doc, method=None):
	allow_cancel(doc)
	delete_draft_lots("Job Card", doc.name)


# ----------------------------------------------------------------------------- outgoing


def on_delivery_note_update(doc, method=None):
	"""Draft delivery notes get one outgoing lot per row that has an outgoing plan, kept in step with the row."""
	if doc.docstatus != 0 or doc.is_return or not setting_int("lots_on_delivery_note", 1):
		return
	existing = {lot.reference_row: lot for lot in lots_for("Delivery Note", doc.name)}
	keep = set()
	count = 0
	for row in doc.items:
		plan = find_plan(row.item_code, "Outgoing")
		if not plan:
			continue
		keep.add(row.name)
		qty = stock_qty(row)
		lot = existing.get(row.name)
		if lot:
			if lot.docstatus == 0:
				resize_lot(lot.name, qty, row.get("batch_no"))
			continue
		if create_lot(
			row.item_code,
			"Outgoing",
			qty,
			plan=plan,
			customer=doc.customer,
			batch_no=row.get("batch_no"),
			warehouse=row.warehouse,
			uom=row.stock_uom,
			reference=("Delivery Note", doc.name, row.name),
		):
			count += 1
	delete_draft_lots("Delivery Note", doc.name, rows=keep)
	if count or keep:
		update_reference_status(frappe._dict(reference_doctype="Delivery Note", reference_name=doc.name))
	announce(count)


def resize_lot(name: str, qty: float, batch_no: str | None) -> None:
	from quality_one.utils.inspection import apply_plan

	lot = frappe.get_doc("QMS Inspection Lot", name)
	if abs(flt(lot.lot_qty) - qty) < 1e-9 and (lot.batch_no or None) == (batch_no or None):
		return
	if lot.readings:
		frappe.msgprint(
			_("Inspection lot {0} already has readings, so it keeps its size of {1}.").format(
				lot.name, lot.lot_qty
			),
			alert=True,
		)
		return
	lot.lot_qty = qty
	lot.batch_no = batch_no
	apply_plan(lot)
	lot.flags.ignore_permissions = True
	lot.save()


def before_delivery_note_submit(doc, method=None):
	if doc.is_return:
		return
	lots = {lot.reference_row: lot for lot in lots_for("Delivery Note", doc.name) if lot.docstatus < 2}
	missing = []
	for row in doc.items:
		plan = find_plan(row.item_code, "Outgoing")
		if not plan or not frappe.get_cached_value("QMS Inspection Plan", plan, "block_delivery"):
			continue
		lot = lots.get(row.name)
		if not lot or lot.status != "Accepted":
			missing.append(
				_("Row {0}: {1} — {2}").format(
					row.idx,
					row.item_code,
					_("lot {0} is {1}").format(lot.name, _(lot.status)) if lot else _("no inspection lot"),
				)
			)
	if missing:
		frappe.throw(
			"<br>".join(missing)
			+ "<br><br>"
			+ _("Outgoing inspection must accept these rows before delivery."),
			title=_("Outgoing Inspection Pending"),
		)


def on_delivery_note_cancel(doc, method=None):
	allow_cancel(doc)
	delete_draft_lots("Delivery Note", doc.name)


# ----------------------------------------------------------------------------- purchasing


def approval_for(supplier: str, item: str):
	"""The approved-supplier record that applies: one for the item wins over the supplier-wide one."""
	rows = frappe.get_all(
		"QMS Approved Supplier",
		filters={"supplier": supplier},
		fields=["name", "item", "status", "valid_until"],
		order_by="modified desc",
	)
	specific = [r for r in rows if r.item == item]
	general = [r for r in rows if not r.item]
	return (specific or general or [None])[0]


def check_purchase_order(doc, method=None):
	if not setting_int("enforce_approved_suppliers", 1) or not doc.supplier:
		return
	errors, warnings = [], []
	on = getdate(doc.get("transaction_date") or today())
	for item in dict.fromkeys(row.item_code for row in doc.items if row.item_code):
		approval = approval_for(doc.supplier, item)
		required = (
			frappe.get_cached_value("Item", item, "qms_requires_approved_supplier")
			if frappe.db.has_column("Item", "qms_requires_approved_supplier")
			else 0
		)
		if approval and approval.status in ("Suspended", "Disqualified"):
			errors.append(
				_("{0}: {1} is {2} on the approved supplier list").format(
					item, doc.supplier, _(approval.status)
				)
			)
		elif required and (not approval or (approval.valid_until and getdate(approval.valid_until) < on)):
			errors.append(
				_("{0} needs an approved supplier and {1} has no valid approval").format(item, doc.supplier)
			)
		elif approval and approval.status in ("Conditional", "Probation"):
			warnings.append(_("{0}: {1} is only {2}").format(item, doc.supplier, _(approval.status)))
	if errors:
		frappe.throw("<br>".join(errors), title=_("Approved Supplier List"))
	if warnings:
		frappe.msgprint(
			"<br>".join(warnings), title=_("Approved Supplier List"), indicator="orange", alert=True
		)


# ----------------------------------------------------------------------------- documents made by dispositions


def _finish(doc):
	doc.flags.ignore_permissions = True
	doc.insert()
	if setting_int("submit_stock_entries"):
		doc.submit()
	return doc


def make_stock_entry(
	item: str,
	qty: float,
	from_warehouse: str,
	to_warehouse: str | None,
	batch_no: str | None,
	ncr: str,
	company: str | None = None,
):
	"""Move nonconforming stock: Material Transfer when there is a target warehouse, else Material Issue."""
	purpose = "Material Transfer" if to_warehouse else "Material Issue"
	se = frappe.new_doc("Stock Entry")
	se.purpose = purpose
	if frappe.db.exists("Stock Entry Type", purpose):
		se.stock_entry_type = purpose
	se.company = company or frappe.db.get_value("Warehouse", from_warehouse, "company") or get_company()
	se.qms_nonconformance = ncr
	se.remarks = _("Disposition of nonconformance {0}").format(ncr)
	uom = frappe.get_cached_value("Item", item, "stock_uom")
	row = se.append(
		"items",
		{
			"item_code": item,
			"qty": flt(qty),
			"uom": uom,
			"stock_uom": uom,
			"conversion_factor": 1,
			"transfer_qty": flt(qty),
			"s_warehouse": from_warehouse,
			"t_warehouse": to_warehouse,
		},
	)
	if batch_no:
		row.batch_no = batch_no
		if frappe.get_meta("Stock Entry Detail").has_field("use_serial_batch_fields"):
			row.use_serial_batch_fields = 1
	return _finish(se)


def make_purchase_return(
	receipt: str, receipt_row: str | None, item: str, qty: float, batch_no: str | None, ncr: str
):
	"""A Purchase Receipt return for part of one row of the original receipt."""
	from erpnext.stock.doctype.purchase_receipt.purchase_receipt import make_purchase_return as make

	ret = make(receipt)
	keep = []
	for row in ret.items:
		original = row.get("purchase_receipt_item")
		if (receipt_row and original == receipt_row) or (
			not receipt_row and row.item_code == item and not keep
		):
			cf = flt(row.conversion_factor) or 1
			row.qty = -flt(qty) / cf
			row.received_qty = row.qty
			row.rejected_qty = 0
			row.stock_qty = -flt(qty)
			if batch_no:
				row.batch_no = batch_no
				row.serial_and_batch_bundle = None
				if frappe.get_meta("Purchase Receipt Item").has_field("use_serial_batch_fields"):
					row.use_serial_batch_fields = 1
			keep.append(row)
	if not keep:
		frappe.throw(_("{0} is not on purchase receipt {1}.").format(item, receipt))
	ret.set("items", keep)
	ret.qms_nonconformance = ncr
	ret.remarks = _("Return for nonconformance {0}").format(ncr)
	ret.run_method("set_missing_values")
	ret.run_method("calculate_taxes_and_totals")
	return _finish(ret)


def make_credit_note(sales_invoice: str, item: str | None, qty: float, complaint: str):
	"""A draft Sales Invoice return (credit note) for the complained-about item."""
	from erpnext.accounts.doctype.sales_invoice.sales_invoice import make_sales_return

	note = make_sales_return(sales_invoice)
	keep = []
	for row in note.items:
		if item and row.item_code != item:
			continue
		if qty:
			row.qty = -min(abs(flt(row.qty)), flt(qty) / (flt(row.conversion_factor) or 1))
		keep.append(row)
		if item:
			break
	if not keep:
		frappe.throw(_("{0} is not on invoice {1}.").format(item, sales_invoice))
	note.set("items", keep)
	note.qms_customer_complaint = complaint
	note.remarks = _("Credit for customer complaint {0}").format(complaint)
	note.run_method("set_missing_values")
	note.run_method("calculate_taxes_and_totals")
	note.flags.ignore_permissions = True
	note.insert()
	return note


def scrap_or_rework_warehouse(disposition: str) -> str | None:
	if disposition == "Scrap":
		return setting("scrap_warehouse")
	if disposition == "Rework":
		return setting("rework_warehouse")
	if disposition == "Return to Supplier":
		return setting("rejected_warehouse")
	return None
