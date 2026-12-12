frappe.ui.form.on("QMS CAPA", {
	refresh(frm) {
		if (frm.is_new()) return;
		const steps = ["Open", "Containment", "Root Cause", "Action Plan", "Implementation", "Verification", "Closed"];
		const at = steps.indexOf(frm.doc.status);
		if (at >= 0) {
			const html = steps
				.map((s, i) => `<span class="indicator-pill ${i < at ? "green" : i === at ? "blue" : "gray"}" style="margin-right:4px">${quality_one.e(__(s))}</span>`)
				.join("");
			frm.dashboard.set_headline(`${html}<div class="qo-muted small" style="margin-top:4px">${quality_one.e(frm.doc.discipline || "")}</div>`);
		}
		if (!["Closed", "Cancelled"].includes(frm.doc.status)) {
			if (frm.doc.status === "Verification") {
				frm.add_custom_button(__("Close CAPA"), () =>
					frappe.prompt({ fieldname: "note", fieldtype: "Small Text", label: __("Lessons learned") }, (v) => frm.call("close_capa", { note: v.note }).then(() => frm.reload_doc()))
				).addClass("btn-primary");
			}
			frm.add_custom_button(__("Cancel"), () =>
				frappe.prompt({ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 }, (v) => frm.call("cancel_capa", { reason: v.reason }).then(() => frm.reload_doc()))
			, __("Actions"));
		} else {
			frm.add_custom_button(__("Reopen"), () =>
				frappe.prompt({ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 }, (v) => frm.call("reopen", { reason: v.reason }).then(() => frm.reload_doc()))
			, __("Actions"));
		}
		frm.add_custom_button(__("8D Report"), () =>
			window.open(`/api/method/frappe.utils.print_format.download_pdf?doctype=${encodeURIComponent(frm.doctype)}&name=${encodeURIComponent(frm.doc.name)}&format=${encodeURIComponent("QMS 8D Report")}`)
		, __("View"));
		if (frm.doc.recurrence_count) {
			frm.dashboard.add_comment(__("{0} similar nonconformance(s) since the actions were done.", [frm.doc.recurrence_count]), "red", true);
		}
	},
	containment_verified(frm) {
		if (frm.doc.containment_verified && !frm.doc.containment) frappe.msgprint(__("Describe the containment first."));
	},
});

frappe.ui.form.on("QMS CAPA Why", {
	whys_add(frm, cdt, cdn) {
		const rows = frm.doc.whys || [];
		const prev = rows.length > 1 ? rows[rows.length - 2] : null;
		frappe.model.set_value(cdt, cdn, "question", prev && prev.answer ? __("Why {0}?", [prev.answer.replace(/[.?]$/, "")]) : __("Why did it happen?"));
	},
});
