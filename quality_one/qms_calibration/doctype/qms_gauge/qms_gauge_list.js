frappe.listview_settings["QMS Gauge"] = {
	add_fields: ["calibration_status", "lifecycle"],
	get_indicator(doc) {
		if (doc.lifecycle !== "Active") return [__(doc.lifecycle), "gray", `lifecycle,=,${doc.lifecycle}`];
		return quality_one.indicator(doc.calibration_status, "calibration_status");
	},
};
