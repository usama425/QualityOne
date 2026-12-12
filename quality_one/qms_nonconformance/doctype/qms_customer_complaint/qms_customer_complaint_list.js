frappe.listview_settings["QMS Customer Complaint"] = {
	add_fields: ["status", "response_due"],
	get_indicator(doc) {
		if (["Open", "Investigating"].includes(doc.status) && doc.response_due && doc.response_due < frappe.datetime.get_today()) return [__("Overdue"), "red", "status,in,Open,Investigating"];
		return quality_one.indicator(doc.status);
	},
};
