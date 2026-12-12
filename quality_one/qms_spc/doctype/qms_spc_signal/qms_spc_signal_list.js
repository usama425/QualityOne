frappe.listview_settings["QMS SPC Signal"] = {
	add_fields: ["status"],
	get_indicator(doc) {
		return [__(doc.status), { Open: "red", Investigating: "orange", Closed: "green" }[doc.status] || "gray", `status,=,${doc.status}`];
	},
};
