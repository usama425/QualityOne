frappe.listview_settings["QMS Inspection Lot"] = {
	add_fields: ["status", "decision", "severity"],
	get_indicator(doc) {
		return quality_one.indicator(doc.status);
	},
};
