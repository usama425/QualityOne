frappe.ui.form.on("QMS Gauge Study", {
	refresh(frm) {
		if (!frm.is_new() && !(frm.doc.readings || []).length) {
			frm.add_custom_button(__("Make Reading Grid"), () => frm.call("make_grid").then(() => frm.reload_doc())).addClass("btn-primary");
		}
		if (frm.doc.verdict) {
			frm.dashboard.set_headline(`${__("% GRR")} <b>${flt(frm.doc.pct_grr, 1)}%</b> · ${__("ndc")} <b>${frm.doc.ndc}</b> · ${quality_one.pill(frm.doc.verdict)}`);
		}
		const wrap = frm.get_field("anova_html").$wrapper.empty();
		if (frm.doc.method === "ANOVA" && frm.doc.verdict) {
			frm.call("anova_table").then((r) => {
				const rows = (r.message || [])
					.map((x) => `<tr><td>${quality_one.e(x.source)}</td><td class="num">${x.df}</td><td class="num">${quality_one.num(x.ss, 6)}</td><td class="num">${x.ms == null ? "" : quality_one.num(x.ms, 6)}</td></tr>`)
					.join("");
				wrap.html(`<h5>${__("ANOVA")}</h5><table class="qo-table"><thead><tr><th>${__("Source")}</th><th class="num">DF</th><th class="num">SS</th><th class="num">MS</th></tr></thead><tbody>${rows}</tbody></table>`);
			});
		}
	},
});
