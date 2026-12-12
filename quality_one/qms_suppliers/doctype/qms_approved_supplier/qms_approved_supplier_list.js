frappe.listview_settings["QMS Approved Supplier"] = {
	add_fields: ["status", "valid_until"],
	get_indicator(doc) {
		if (doc.valid_until && doc.valid_until < frappe.datetime.get_today() && ["Approved", "Conditional", "Probation"].includes(doc.status)) return [__("Expired"), "orange", "valid_until,<,Today"];
		return quality_one.indicator(doc.status);
	},
};
