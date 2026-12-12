frappe.listview_settings["QMS Supplier Corrective Action"] = {
	add_fields: ["status", "response_due"],
	get_indicator(doc) {
		if (doc.status === "Sent" && doc.response_due && doc.response_due < frappe.datetime.get_today()) return [__("Overdue"), "red", "status,=,Sent"];
		return quality_one.indicator(doc.status);
	},
};
