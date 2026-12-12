// A Quality section on ERPNext forms: inspection lots, holds and nonconformances of the record.
// The same file serves several doctypes, so it registers its handlers once.
(() => {
	if (window.__quality_one_erpnext_forms) return;
	window.__quality_one_erpnext_forms = true;
	const DOCTYPES = ["Purchase Receipt", "Delivery Note", "Stock Entry", "Job Card", "Batch", "Item", "Supplier"];
	const show = (frm) => {
		if (frm.is_new() || !window.quality_one) return;
		quality_one.call("quality_summary", { doctype: frm.doctype, name: frm.doc.name }).then((r) => {
			if (!r || (!r.lots.length && !r.holds.length && !r.ncrs.length && !r.extra)) return;
			const e = quality_one.e;
			const lots = r.lots
				.map((l) => `<tr><td>${quality_one.link("QMS Inspection Lot", l.name)}</td><td>${e(l.item_code || l.item)}</td><td>${e(l.batch_no || "")}</td><td>${e(__(l.stage))}</td><td>${quality_one.pill(l.status)}</td></tr>`)
				.join("");
			const holds = r.holds
				.map((h) => `<tr><td>${quality_one.link("QMS Quality Hold", h.name)}</td><td>${e(h.item)}</td><td>${e(h.batch_no || "")}</td><td>${e(__(h.reason))}</td><td>${quality_one.pill("Active", "red")}</td></tr>`)
				.join("");
			const ncrs = r.ncrs
				.map((n) => `<tr><td>${quality_one.link("QMS Nonconformance", n.name)}</td><td colspan="2">${e(n.title || "")}</td><td>${e(__(n.severity))}</td><td>${quality_one.pill(n.status)}</td></tr>`)
				.join("");
			const html = `
				${r.extra ? `<div style="margin-bottom:8px">${r.extra}</div>` : ""}
				<table class="qo-table">
					${lots ? `<tr><th colspan="5">${__("Inspection Lots")}</th></tr>${lots}` : ""}
					${holds ? `<tr><th colspan="5">${__("Active Quality Holds")}</th></tr>${holds}` : ""}
					${ncrs ? `<tr><th colspan="5">${__("Nonconformances")}</th></tr>${ncrs}` : ""}
				</table>`;
			if (frm.__qo_section) frm.__qo_section.remove();
			frm.__qo_section = frm.dashboard.add_section(html, __("Quality"));
			frm.dashboard.show();
			const accepted = r.lots.filter((l) => l.status === "Accepted" && ["Final", "Outgoing"].includes(l.stage)).map((l) => l.name);
			if (frm.doctype === "Delivery Note" && accepted.length) {
				frm.add_custom_button(__("Certificates of Analysis"), () => {
					window.open(
						`/api/method/frappe.utils.print_format.download_multi_pdf?doctype=${encodeURIComponent("QMS Inspection Lot")}&name=${encodeURIComponent(JSON.stringify(accepted))}&format=${encodeURIComponent("QMS Certificate of Analysis")}`
					);
				}, __("Quality"));
			}
		});
	};
	const buttons = (frm) => {
		if (frm.is_new()) return;
		const group = __("Quality");
		if (frm.doctype === "Item") {
			frm.add_custom_button(__("Inspection Plans"), () => frappe.set_route("List", "QMS Inspection Plan", { item: frm.doc.name }), group);
			frm.add_custom_button(__("New Inspection Plan"), () => frappe.new_doc("QMS Inspection Plan", { item: frm.doc.name }), group);
			frm.add_custom_button(__("SPC Charts"), () => frappe.set_route("List", "QMS SPC Chart", { item: frm.doc.name }), group);
		} else if (frm.doctype === "Supplier") {
			frm.add_custom_button(__("Approved Supplier List"), () => frappe.set_route("List", "QMS Approved Supplier", { supplier: frm.doc.name }), group);
			frm.add_custom_button(__("Scorecards"), () => frappe.set_route("List", "QMS Supplier Scorecard", { supplier: frm.doc.name }), group);
			frm.add_custom_button(__("New SCAR"), () => frappe.new_doc("QMS Supplier Corrective Action", { supplier: frm.doc.name }), group);
		} else if (frm.doctype === "Batch") {
			frm.add_custom_button(__("Put on Hold"), () => frappe.new_doc("QMS Quality Hold", { item: frm.doc.item, batch_no: frm.doc.name, reason: "Other" }), group);
			frm.add_custom_button(__("Raise Nonconformance"), () => frappe.new_doc("QMS Nonconformance", { item: frm.doc.item, batch_no: frm.doc.name }), group);
		} else if (frm.doc.docstatus === 1) {
			frm.add_custom_button(__("Inspection Lots"), () => frappe.set_route("List", "QMS Inspection Lot", { reference_name: frm.doc.name }), group);
		}
	};
	DOCTYPES.forEach((doctype) =>
		frappe.ui.form.on(doctype, {
			refresh(frm) {
				buttons(frm);
				show(frm);
			},
		})
	);
})();
