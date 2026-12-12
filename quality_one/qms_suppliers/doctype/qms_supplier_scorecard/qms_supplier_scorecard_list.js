frappe.listview_settings["QMS Supplier Scorecard"] = {
	add_fields: ["grade"],
	get_indicator(doc) {
		return doc.grade ? [__("Grade {0}", [doc.grade]), quality_one.COLORS[doc.grade], `grade,=,${doc.grade}`] : [__("No Grade"), "gray"];
	},
};
