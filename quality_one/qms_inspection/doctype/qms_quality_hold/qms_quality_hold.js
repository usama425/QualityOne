frappe.ui.form.on("QMS Quality Hold", {
	setup(frm) {
		frm.set_query("batch_no", () => ({ filters: { item: frm.doc.item || undefined } }));
	},
	refresh(frm) {
		if (!frm.is_new() && frm.doc.status === "Active") {
			frm.add_custom_button(__("Release"), () => {
				frappe.prompt(
					{ fieldname: "note", fieldtype: "Small Text", label: __("Why may the stock move again?"), reqd: 1 },
					(v) => frm.call("release", { note: v.note }).then(() => frm.reload_doc()),
					__("Release Hold")
				);
			}).addClass("btn-primary");
			frm.add_custom_button(__("Raise Nonconformance"), () =>
				frappe.new_doc("QMS Nonconformance", { item: frm.doc.item, batch_no: frm.doc.batch_no, warehouse: frm.doc.warehouse, qty_nonconforming: frm.doc.qty })
			);
		}
	},
});
