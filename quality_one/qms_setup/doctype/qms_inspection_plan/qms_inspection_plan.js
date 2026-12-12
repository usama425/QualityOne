frappe.ui.form.on("QMS Inspection Plan", {
	setup(frm) {
		frm.set_query("characteristic", "characteristics", () => ({}));
	},
	refresh(frm) {
		frm.trigger("render_preview");
		if (!frm.is_new()) {
			frm.add_custom_button(__("Inspection Lots"), () => frappe.set_route("List", "QMS Inspection Lot", { inspection_plan: frm.doc.name }), __("View"));
			frm.add_custom_button(__("Sampling States"), () => frappe.set_route("List", "QMS Sampling State", { inspection_plan: frm.doc.name }), __("View"));
			frm.add_custom_button(__("Copy for Another Item"), () => {
				frappe.prompt(
					[
						{ fieldname: "item", fieldtype: "Link", options: "Item", label: __("Item"), reqd: 1 },
						{ fieldname: "plan_name", fieldtype: "Data", label: __("Plan Name"), reqd: 1 },
					],
					(v) => quality_one.call("copy_plan", { plan: frm.doc.name, item: v.item, plan_name: v.plan_name }).then((name) => frappe.set_route("Form", "QMS Inspection Plan", name)),
					__("Copy Plan")
				);
			});
		}
	},
	render_preview(frm) {
		const wrap = frm.get_field("oc_html").$wrapper;
		if (frm.is_new()) {
			wrap.html(`<div class="qo-muted">${__("Save the plan to see the sampling plans and the OC curve.")}</div>`);
			return;
		}
		const lot = frm.__qo_lot || 1000;
		wrap.html(`<div class="qo-muted">${__("Loading...")}</div>`);
		quality_one.call("plan_preview", { plan: frm.doc.name, lot_qty: lot }).then((r) => {
			const e = quality_one.e;
			let rows = "";
			Object.entries(r.severities).forEach(([sev, p]) => {
				Object.entries(p.classes).forEach(([cls, c]) => {
					rows += `<tr><td>${e(__(sev))}</td><td>${e(__(cls))}</td><td>${e(c.letter || p.letter || "—")}</td><td class="num">${c.n}</td><td class="num">${c.ac}</td><td class="num">${c.re}</td></tr>`;
				});
			});
			const aoql = r.aoql ? `${flt(r.aoql[0] * 100, 2)}%` : "—";
			wrap.html(`
				<div class="qo-grid-2">
					<div>
						<div class="form-inline" style="margin-bottom:8px">
							<label class="qo-muted" style="margin-right:8px">${__("Lot size")}</label>
							<input type="number" class="form-control input-xs qo-lot" style="width:120px" value="${r.lot_qty}">
						</div>
						<table class="qo-table">
							<thead><tr><th>${__("Severity")}</th><th>${__("Class")}</th><th>${__("Code")}</th><th class="num">n</th><th class="num">Ac</th><th class="num">Re</th></tr></thead>
							<tbody>${rows || `<tr><td colspan="6" class="qo-muted">${__("Add characteristics judged on the lot plan.")}</td></tr>`}</tbody>
						</table>
						<p class="qo-muted small" style="margin-top:8px">
							${__("AOQL (normal, {0} defects): {1}", [__(r.oc_class || ""), aoql])}<br>
							${r.producer_point != null ? __("95% acceptance at {0}% defective; 10% acceptance (LTPD) at {1}%", [flt(r.producer_point * 100, 2), flt(r.consumer_point * 100, 2)]) : ""}
						</p>
					</div>
					<div class="qo-oc"></div>
				</div>`);
			wrap.find(".qo-lot").on("change", function () {
				frm.__qo_lot = cint(this.value) || 1000;
				frm.trigger("render_preview");
			});
			if (r.oc.length) {
				new frappe.Chart(wrap.find(".qo-oc")[0], {
					title: __("Operating characteristic (normal, {0})", [__(r.oc_class)]),
					type: "line",
					height: 220,
					data: { labels: r.oc.map((p) => `${flt(p[0], 2)}%`), datasets: [{ name: __("Probability of acceptance"), values: r.oc.map((p) => p[1]) }] },
					lineOptions: { regionFill: 1, hideDots: 1 },
					axisOptions: { xIsSeries: 1 },
					colors: ["#1d4ed8"],
				});
			}
		});
	},
});

frappe.ui.form.on("QMS Inspection Plan Characteristic", {
	characteristic(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.characteristic) return;
		frappe.db.get_value("QMS Inspection Characteristic", row.characteristic, ["default_class", "characteristic_type"]).then((r) => {
			if (r.message) {
				frappe.model.set_value(cdt, cdn, "defect_class", r.message.default_class || "Major");
				frappe.model.set_value(cdt, cdn, "characteristic_type", r.message.characteristic_type);
			}
		});
	},
});
