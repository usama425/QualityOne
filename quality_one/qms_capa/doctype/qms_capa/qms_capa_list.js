frappe.listview_settings["QMS CAPA"] = {
	add_fields: ["status", "target_date"],
	get_indicator(doc) {
		if (!["Closed", "Cancelled"].includes(doc.status) && doc.target_date && doc.target_date < frappe.datetime.get_today()) return [__("Overdue"), "red", "status,not in,Closed,Cancelled"];
		return quality_one.indicator(doc.status);
	},
};
