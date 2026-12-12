frappe.query_reports["QMS CAPA Tracker"] = {
	filters: [
		{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: "\nOpen\nContainment\nRoot Cause\nAction Plan\nImplementation\nVerification\nClosed\nCancelled" },
		{ fieldname: "owner_user", label: __("CAPA Owner"), fieldtype: "Link", options: "User" },
		{ fieldname: "overdue_only", label: __("Overdue Only"), fieldtype: "Check" },
		{ fieldname: "include_closed", label: __("Include Closed"), fieldtype: "Check" },
	],
};
