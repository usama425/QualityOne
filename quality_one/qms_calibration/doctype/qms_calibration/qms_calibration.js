frappe.ui.form.on("QMS Calibration", {
	setup(frm) {
		frm.set_query("gauge", () => ({ filters: { lifecycle: ["in", ["Active", "Out of Service"]] } }));
	},
	refresh(frm) {
		if (frm.doc.docstatus === 1 && frm.doc.as_found_result === "Fail" && (frm.doc.impacts || []).length && !frm.doc.impact_ncr) {
			frm.add_custom_button(__("Raise Nonconformance for Suspect Lots"), () =>
				frm.call("raise_impact_ncr").then((r) => frappe.set_route("Form", "QMS Nonconformance", r.message))
			).addClass("btn-primary");
		}
		if (frm.doc.docstatus === 1) {
			frm.add_custom_button(__("Calibration Certificate"), () =>
				window.open(`/api/method/frappe.utils.print_format.download_pdf?doctype=${encodeURIComponent(frm.doctype)}&name=${encodeURIComponent(frm.doc.name)}&format=${encodeURIComponent("QMS Calibration Certificate")}`)
			);
		}
		if (frm.doc.result) {
			frm.dashboard.set_headline(
				`${__("As found")}: ${quality_one.pill(frm.doc.as_found_result || "—")} · ${__("As left")}: ${quality_one.pill(frm.doc.result)}${frm.doc.next_due ? " · " + __("next due {0}", [frappe.datetime.str_to_user(frm.doc.next_due)]) : ""}`
			);
		}
	},
	gauge(frm) {
		if (!frm.doc.gauge || (frm.doc.points || []).length) return;
		frappe.db.get_value("QMS Gauge", frm.doc.gauge, ["reference_points", "tolerance"]).then((r) => {
			const g = r.message || {};
			(g.reference_points || "")
				.split(/[\s,]+/)
				.filter(Boolean)
				.forEach((v) => frm.add_child("points", { reference_value: flt(v), tolerance: g.tolerance }));
			frm.refresh_field("points");
		});
	},
});
