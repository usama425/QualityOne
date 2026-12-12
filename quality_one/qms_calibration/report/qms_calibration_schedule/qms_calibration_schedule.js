frappe.query_reports["QMS Calibration Schedule"] = {
	filters: [
		{ fieldname: "days", label: __("Due within (days)"), fieldtype: "Int", default: 30 },
		{ fieldname: "gauge_type", label: __("Gauge Type"), fieldtype: "Data" },
		{ fieldname: "custodian", label: __("Custodian"), fieldtype: "Link", options: "User" },
		{ fieldname: "show_all", label: __("Show Every Gauge"), fieldtype: "Check" },
	],
};
