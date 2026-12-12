frappe.ui.form.on("QMS FMEA", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Open CAPA for High-Priority Rows"), () => {
			const rows = (frm.doc.rows || []).filter((r) => r.priority === "High");
			if (!rows.length) return frappe.msgprint(__("No high-priority rows."));
			frappe.new_doc("QMS CAPA", {
				capa_type: "Preventive",
				source: "Risk Assessment",
				title: __("FMEA {0}: {1}", [frm.doc.name, rows[0].failure_mode]),
				item: frm.doc.item,
				fmea: frm.doc.name,
				problem_statement: rows.map((r) => `${r.process_step}: ${r.failure_mode} (RPN ${r.rpn})`).join("\n"),
			});
		});
	},
});

frappe.ui.form.on("QMS FMEA Row", {
	severity: (frm, cdt, cdn) => update_rpn(cdt, cdn),
	occurrence: (frm, cdt, cdn) => update_rpn(cdt, cdn),
	detection: (frm, cdt, cdn) => update_rpn(cdt, cdn),
});

function update_rpn(cdt, cdn) {
	const r = locals[cdt][cdn];
	if (r.severity && r.occurrence && r.detection) frappe.model.set_value(cdt, cdn, "rpn", r.severity * r.occurrence * r.detection);
}
