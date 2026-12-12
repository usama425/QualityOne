frappe.ui.form.on("QMS Gauge", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Calibrate"), () => frappe.new_doc("QMS Calibration", { gauge: frm.doc.name, provider: frm.doc.provider, supplier: frm.doc.supplier })).addClass("btn-primary");
		frm.add_custom_button(__("Gauge R&R Study"), () => frappe.new_doc("QMS Gauge Study", { gauge: frm.doc.name, tolerance: frm.doc.tolerance ? frm.doc.tolerance * 2 : null }), __("Create"));
		frm.add_custom_button(__("Calibrations"), () => frappe.set_route("List", "QMS Calibration", { gauge: frm.doc.name }), __("View"));
		frm.add_custom_button(__("Inspections with this Gauge"), () => frappe.set_route("query-report", "QMS Lot Acceptance", { gauge: frm.doc.name }), __("View"));
		const usable = frm.doc.lifecycle === "Active" && ["Calibrated", "Due Soon"].includes(frm.doc.calibration_status);
		frm.dashboard.set_headline(
			usable
				? `<span class="qo-pass">${__("Usable")}</span> · ${__("next calibration {0}", [frappe.datetime.str_to_user(frm.doc.next_due)])}`
				: `<span class="qo-fail">${__("Not usable")}</span> · ${quality_one.e(__(frm.doc.lifecycle === "Active" ? frm.doc.calibration_status : frm.doc.lifecycle))}`
		);
	},
});
