frappe.ui.form.on("QMS Inspection Lot", {
	setup(frm) {
		frm.set_query("inspection_plan", () => ({ filters: { item: frm.doc.item || undefined, stage: frm.doc.stage || undefined, is_active: 1 } }));
		frm.set_query("batch_no", () => ({ filters: { item: frm.doc.item || undefined } }));
		frm.set_query("gauge", "results", () => ({ filters: { lifecycle: "Active" } }));
		frm.set_query("gauge", "readings", () => ({ filters: { lifecycle: "Active" } }));
		frm.set_query("characteristic", "readings", () => ({ filters: { name: ["in", (frm.doc.results || []).map((r) => r.characteristic)] } }));
	},
	refresh(frm) {
		frm.trigger("render_plan");
		if (!frm.is_new() && frm.doc.docstatus === 0) {
			frm.add_custom_button(__("Enter Readings"), () => frappe.set_route("qms-inspection-station", { lot: frm.doc.name })).addClass("btn-primary");
		}
		if (!frm.is_new()) {
			frm.add_custom_button(__("Inspection Station"), () => frappe.set_route("qms-inspection-station", { lot: frm.doc.name }), __("View"));
		}
		if (frm.doc.docstatus === 1 && ["Final", "Outgoing"].includes(frm.doc.stage) && frm.doc.status === "Accepted") {
			frm.add_custom_button(__("Certificate of Analysis"), () => {
				window.open(
					`/api/method/frappe.utils.print_format.download_pdf?doctype=${encodeURIComponent(frm.doctype)}&name=${encodeURIComponent(frm.doc.name)}&format=${encodeURIComponent("QMS Certificate of Analysis")}`
				);
			});
		}
		if (frm.doc.docstatus === 1 && frm.doc.status === "Rejected" && !frm.doc.nonconformance) {
			frm.add_custom_button(__("Raise Nonconformance"), () =>
				quality_one.call("ncr_from_lot", { lot: frm.doc.name }).then((name) => frappe.set_route("Form", "QMS Nonconformance", name))
			);
		}
		if (frm.doc.decision) {
			frm.dashboard.set_headline(
				`<span class="${frm.doc.decision === "Accept" ? "qo-pass" : "qo-fail"}">${frm.doc.decision === "Accept" ? __("Accept") : __("Reject")}</span> — ${quality_one.e(frm.doc.decision_reason || "")}`
			);
		}
	},
	render_plan(frm) {
		const e = quality_one.e;
		const rows = ["Critical", "Major", "Minor"]
			.filter((c) => cint(frm.doc[`${c.toLowerCase()}_n`]))
			.map((c) => {
				const k = c.toLowerCase();
				const found = cint(frm.doc[`${k}_defectives`]);
				const bad = found >= cint(frm.doc[`${k}_re`]);
				return `<tr><td>${quality_one.pill(c)}</td><td class="num">${frm.doc[`${k}_n`]}</td><td class="num">${frm.doc[`${k}_ac`]}</td><td class="num">${frm.doc[`${k}_re`]}</td><td class="num ${bad ? "qo-fail" : ""}">${found}</td></tr>`;
			})
			.join("");
		frm.get_field("plan_html").$wrapper.html(
			rows
				? `<table class="qo-plan"><thead><tr><th>${__("Class")}</th><th>n</th><th>Ac</th><th>Re</th><th>${__("Found")}</th></tr></thead><tbody>${rows}</tbody></table>
				   <div class="qo-muted small">${e(frm.doc.sampling_method || "")}${frm.doc.code_letter ? " · " + __("Code letter {0}", [frm.doc.code_letter]) : ""} · ${e(__(frm.doc.severity || ""))}</div>`
				: ""
		);
	},
});
