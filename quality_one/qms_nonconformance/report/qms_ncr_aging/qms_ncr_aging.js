frappe.query_reports["QMS NCR Aging"] = {
	filters: [
		{ fieldname: "severity", label: __("Severity"), fieldtype: "Select", options: "\nCritical\nMajor\nMinor" },
		{ fieldname: "source", label: __("Source"), fieldtype: "Select", options: "\nIncoming Inspection\nIn-Process Inspection\nFinal Inspection\nOutgoing Inspection\nCustomer Complaint\nSupplier\nInternal\nCalibration\nSPC Signal\nAudit" },
		{ fieldname: "owner_user", label: __("NCR Owner"), fieldtype: "Link", options: "User" },
		{ fieldname: "item", label: __("Item"), fieldtype: "Link", options: "Item" },
	],
};
