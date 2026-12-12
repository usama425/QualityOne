frappe.ui.form.on("QMS Sampling State", {
	refresh(frm) {
		if (frm.doc.severity === "Discontinued") {
			frm.add_custom_button(__("Resume on Tightened"), () =>
				frappe.prompt({ fieldname: "note", fieldtype: "Small Text", label: __("Corrective action accepted"), reqd: 1 }, (v) =>
					frm.call("resume_after_corrective_action", { note: v.note }).then(() => frm.reload_doc())
				)
			);
		}
	},
});
