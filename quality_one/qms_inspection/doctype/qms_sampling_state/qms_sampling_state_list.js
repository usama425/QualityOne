frappe.listview_settings["QMS Sampling State"] = {
	add_fields: ["severity"],
	get_indicator(doc) {
		return quality_one.indicator(doc.severity, "severity");
	},
};
