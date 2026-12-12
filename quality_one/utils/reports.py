"""Small helpers shared by the QualityOne script reports."""

from frappe import _
from frappe.utils import add_days, getdate


def col(
	label: str, fieldname: str, fieldtype: str = "Data", width: int = 120, options: str | None = None
) -> dict:
	column = {"label": _(label), "fieldname": fieldname, "fieldtype": fieldtype, "width": width}
	if options:
		column["options"] = options
	return column


def date_range(filters) -> tuple:
	"""(from, to exclusive) from the report filters."""
	start = getdate(filters.get("from_date"))
	end = add_days(getdate(filters.get("to_date")), 1)
	return start, end
