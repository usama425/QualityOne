frappe.ui.form.on("QualityOne Settings", {
	setup(frm) {
		["rejected_warehouse", "scrap_warehouse", "rework_warehouse"].forEach((f) =>
			frm.set_query(f, () => ({ filters: { is_group: 0, company: frm.doc.company || undefined } }))
		);
	},
	refresh(frm) {
		frm.add_custom_button(__("Load Demo Data"), () => {
			frappe.confirm(__("Create demo items, plans, gauges and a few months of inspections, NCRs, CAPAs and calibrations?"), () =>
				frappe.call({ method: "quality_one.api.load_demo", freeze: true, freeze_message: __("Creating demo data...") }).then((r) => {
					frappe.msgprint(r.message || __("Demo data created."));
				})
			);
		});
		frm.add_custom_button(__("Run Daily Checks Now"), () =>
			frappe.call({ method: "quality_one.api.run_daily", freeze: true }).then(() => frappe.show_alert({ message: __("Done"), indicator: "green" }))
		);
	},
});
