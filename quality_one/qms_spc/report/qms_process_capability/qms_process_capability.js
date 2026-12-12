frappe.query_reports["QMS Process Capability"] = {
	filters: [
		{ fieldname: "item", label: __("Item"), fieldtype: "Link", options: "Item" },
		{ fieldname: "capability_status", label: __("Capability"), fieldtype: "Select", options: "\nCapable\nMarginal\nNot Capable" },
		{ fieldname: "include_inactive", label: __("Include Inactive Charts"), fieldtype: "Check" },
	],
};
