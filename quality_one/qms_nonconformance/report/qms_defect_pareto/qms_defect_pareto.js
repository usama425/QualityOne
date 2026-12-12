frappe.query_reports["QMS Defect Pareto"] = {
	filters: [
		{ fieldname: "from_date", label: __("From"), fieldtype: "Date", default: frappe.datetime.add_days(frappe.datetime.get_today(), -90), reqd: 1 },
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "group_by", label: __("Group By"), fieldtype: "Select", options: "Defect\nCategory\nItem\nSupplier", default: "Defect" },
		{ fieldname: "source", label: __("Source"), fieldtype: "Select", options: "\nIncoming Inspection\nIn-Process Inspection\nFinal Inspection\nOutgoing Inspection\nCustomer Complaint\nSupplier\nInternal\nCalibration\nSPC Signal\nAudit" },
		{ fieldname: "item", label: __("Item"), fieldtype: "Link", options: "Item" },
		{ fieldname: "supplier", label: __("Supplier"), fieldtype: "Link", options: "Supplier" },
	],
};
