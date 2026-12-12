frappe.listview_settings["QMS Nonconformance"] = {
	add_fields: ["status", "severity"],
	get_indicator(doc) {
		return quality_one.indicator(doc.status);
	},
};
