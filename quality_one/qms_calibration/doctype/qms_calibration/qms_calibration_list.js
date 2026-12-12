frappe.listview_settings["QMS Calibration"] = {
	add_fields: ["result", "as_found_result"],
	get_indicator(doc) {
		if (doc.docstatus === 2) return [__("Cancelled"), "gray"];
		if (!doc.result) return [__("Draft"), "gray"];
		return doc.result === "Pass" ? [doc.as_found_result === "Fail" ? __("Adjusted") : __("Pass"), doc.as_found_result === "Fail" ? "orange" : "green", "result,=,Pass"] : [__("Fail"), "red", "result,=,Fail"];
	},
};
