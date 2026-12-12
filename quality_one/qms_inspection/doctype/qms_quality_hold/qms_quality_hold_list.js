frappe.listview_settings["QMS Quality Hold"] = {
	add_fields: ["status", "reason"],
	get_indicator(doc) {
		return doc.status === "Active" ? [__("On Hold"), "red", "status,=,Active"] : [__("Released"), "green", "status,=,Released"];
	},
};
