frappe.ui.form.on("QMS Nonconformance", {
	setup(frm) {
		frm.set_query("batch_no", () => ({ filters: { item: frm.doc.item || undefined } }));
		frm.set_query("warehouse", () => ({ filters: { is_group: 0, company: frm.doc.company || undefined } }));
	},
	refresh(frm) {
		if (frm.is_new()) return;
		const open = !["Closed", "Cancelled"].includes(frm.doc.status);
		if (open && frm.doc.mrb_required && !frm.doc.mrb_approved_by && (frm.doc.dispositions || []).length) {
			frm.add_custom_button(__("Approve Dispositions"), () =>
				frappe.prompt({ fieldname: "comment", fieldtype: "Small Text", label: __("MRB comment") }, (v) =>
					frm.call("approve_dispositions", { comment: v.comment }).then(() => frm.reload_doc())
				)
			).addClass("btn-primary");
		}
		if (open) {
			const planned = (frm.doc.dispositions || []).filter((r) => r.status === "Planned");
			planned.forEach((r) => {
				frm.add_custom_button(`${__(r.disposition)} · ${r.qty}`, () =>
					frappe.confirm(__("Carry out this disposition now?"), () =>
						frm.call("execute_disposition", { row: r.name }).then((res) => {
							frm.reload_doc();
							const m = res.message || {};
							if (m.document) frappe.show_alert({ message: __("{0} {1} created", [__(m.document[0]), m.document[1]]), indicator: "green" });
							if (m.lot) frappe.show_alert({ message: __("Reinspection lot {0} created", [m.lot]), indicator: "blue" });
						})
					), __("Carry Out"));
			});
			frm.add_custom_button(__("Close"), () =>
				frappe.prompt({ fieldname: "note", fieldtype: "Small Text", label: __("Closure note") }, (v) => frm.call("close_ncr", { note: v.note }).then(() => frm.reload_doc()))
			, __("Actions"));
			frm.add_custom_button(__("Cancel"), () =>
				frappe.prompt({ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 }, (v) => frm.call("cancel_ncr", { reason: v.reason }).then(() => frm.reload_doc()))
			, __("Actions"));
		}
		if (!frm.doc.capa && frm.doc.status !== "Cancelled") {
			frm.add_custom_button(__("Open CAPA"), () => frm.call("make_capa").then((r) => frappe.set_route("Form", "QMS CAPA", r.message)), __("Actions"));
		}
		if (frm.doc.supplier && !frm.doc.scar && frm.doc.status !== "Cancelled") {
			frm.add_custom_button(__("Request Supplier Corrective Action"), () => frm.call("make_scar").then((r) => frappe.set_route("Form", "QMS Supplier Corrective Action", r.message)), __("Actions"));
		}
		if (frm.doc.capa_required && !frm.doc.capa) {
			frm.dashboard.add_comment(__("A CAPA is required before closing (critical or repeat nonconformance)."), "orange", true);
		}
		if (frm.doc.repeat_count) {
			frm.dashboard.add_comment(__("{0} similar nonconformance(s) for this item and defect in the repeat window.", [frm.doc.repeat_count]), "yellow", true);
		}
	},
});

frappe.ui.form.on("QMS NCR Disposition", {
	qty(frm) {
		const total = (frm.doc.dispositions || []).filter((r) => r.status !== "Cancelled").reduce((a, r) => a + flt(r.qty), 0);
		if (frm.doc.qty_nonconforming && total > frm.doc.qty_nonconforming) {
			frappe.show_alert({ message: __("Dispositions cover {0}, more than {1}", [total, frm.doc.qty_nonconforming]), indicator: "orange" });
		}
	},
});
