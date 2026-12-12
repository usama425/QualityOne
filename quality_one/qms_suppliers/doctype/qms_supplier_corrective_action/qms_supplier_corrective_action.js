frappe.ui.form.on("QMS Supplier Corrective Action", {
	refresh(frm) {
		if (frm.is_new()) return;
		const s = frm.doc.status;
		if (["Draft", "Rejected"].includes(s)) {
			frm.add_custom_button(s === "Draft" ? __("Send to Supplier") : __("Send Again"), () => frm.call("send").then(() => frm.reload_doc())).addClass("btn-primary");
		}
		if (s === "Sent") {
			frm.add_custom_button(__("Resend Link"), () => frm.call("send").then(() => frm.reload_doc()), __("Actions"));
		}
		if (s === "Responded") {
			frm.add_custom_button(__("Accept Answer"), () =>
				frappe.prompt({ fieldname: "comment", fieldtype: "Small Text", label: __("Comment") }, (v) => frm.call("review", { accept: 1, comment: v.comment }).then(() => frm.reload_doc()))
			).addClass("btn-primary");
			frm.add_custom_button(__("Send Back"), () =>
				frappe.prompt({ fieldname: "comment", fieldtype: "Small Text", label: __("What is missing?"), reqd: 1 }, (v) => frm.call("review", { accept: 0, comment: v.comment }).then(() => frm.reload_doc()))
			);
		}
		if (s === "Accepted") {
			frm.add_custom_button(__("Close"), () => frm.call("close_scar").then(() => frm.reload_doc())).addClass("btn-primary");
		}
		if (!["Closed", "Cancelled"].includes(s)) {
			frm.add_custom_button(__("Cancel"), () =>
				frappe.prompt({ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 }, (v) => frm.call("cancel_scar", { reason: v.reason }).then(() => frm.reload_doc()))
			, __("Actions"));
		}
		if (s === "Sent" && frm.doc.response_due && frm.doc.response_due < frappe.datetime.get_today()) {
			frm.dashboard.add_comment(__("The supplier's answer was due on {0}.", [frappe.datetime.str_to_user(frm.doc.response_due)]), "red", true);
		}
	},
});
