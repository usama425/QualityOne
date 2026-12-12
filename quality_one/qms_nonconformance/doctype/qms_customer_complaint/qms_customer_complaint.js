frappe.ui.form.on("QMS Customer Complaint", {
	setup(frm) {
		frm.set_query("delivery_note", () => ({ filters: { customer: frm.doc.customer || undefined, docstatus: 1 } }));
		frm.set_query("sales_invoice", () => ({ filters: { customer: frm.doc.customer || undefined, docstatus: 1, is_return: 0 } }));
		frm.set_query("batch_no", () => ({ filters: { item: frm.doc.item || undefined } }));
	},
	refresh(frm) {
		if (frm.is_new()) return;
		const open = !["Closed", "Rejected"].includes(frm.doc.status);
		if (open && !frm.doc.nonconformance) {
			frm.add_custom_button(__("Start Investigation"), () => frm.call("start_investigation").then(() => frm.reload_doc())).addClass("btn-primary");
		}
		if (open) {
			if (!frm.doc.capa) frm.add_custom_button(__("Open 8D CAPA"), () => frm.call("make_capa").then((r) => frappe.set_route("Form", "QMS CAPA", r.message)), __("Actions"));
			if (frm.doc.sales_invoice && !frm.doc.credit_note) frm.add_custom_button(__("Draft Credit Note"), () => frm.call("make_credit_note").then((r) => frappe.set_route("Form", "Sales Invoice", r.message)), __("Actions"));
			frm.add_custom_button(__("Email the Response"), () => frm.call("send_response").then(() => frm.reload_doc()), __("Actions"));
			frm.add_custom_button(__("Close"), () =>
				frappe.prompt({ fieldname: "satisfied", fieldtype: "Select", options: "\nYes\nNo", label: __("Customer satisfied?") }, (v) =>
					frm.call("close_complaint", { satisfied: v.satisfied }).then(() => frm.reload_doc())
				)
			, __("Actions"));
			frm.add_custom_button(__("Reject"), () =>
				frappe.prompt({ fieldname: "reason", fieldtype: "Small Text", label: __("Why is the complaint not justified?"), reqd: 1 }, (v) =>
					frm.call("reject_complaint", { reason: v.reason }).then(() => frm.reload_doc())
				)
			, __("Actions"));
		}
		if (open && frm.doc.response_due && frappe.datetime.get_diff(frm.doc.response_due, frappe.datetime.get_today()) < 0 && frm.doc.status !== "Responded") {
			frm.dashboard.add_comment(__("The response was due on {0}.", [frappe.datetime.str_to_user(frm.doc.response_due)]), "red", true);
		}
	},
});
