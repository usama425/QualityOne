frappe.listview_settings["QMS SPC Chart"] = {
	add_fields: ["capability_status", "open_signals"],
	get_indicator(doc) {
		if (doc.open_signals) return [__("Signals"), "red", "open_signals,>,0"];
		return doc.capability_status ? quality_one.indicator(doc.capability_status, "capability_status") : [__("No Spec"), "gray"];
	},
};
