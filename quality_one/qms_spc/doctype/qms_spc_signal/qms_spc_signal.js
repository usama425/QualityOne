frappe.ui.form.on("QMS SPC Signal", {
	refresh(frm) {
		if (!frm.is_new() && !frm.doc.nonconformance && frm.doc.status !== "Closed") {
			frm.add_custom_button(__("Raise Nonconformance"), () =>
				quality_one.call("ncr_from_signal", { signal: frm.doc.name }).then((name) => frappe.set_route("Form", "QMS Nonconformance", name))
			);
		}
		if (!frm.is_new()) {
			frm.add_custom_button(__("Open CAPA"), () => frappe.new_doc("QMS CAPA", { source: "SPC Signal", spc_signal: frm.doc.name, title: frm.doc.rule_text }));
		}
	},
});
