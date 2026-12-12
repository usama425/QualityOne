frappe.ui.form.on("QMS SPC Chart", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Load Past Lots"), () =>
			frm.call("load_history").then((r) => {
				frappe.show_alert({ message: __("{0} subgroup(s) added", [r.message || 0]), indicator: "green" });
				frm.reload_doc();
			})
		);
		frm.add_custom_button(frm.doc.limits_frozen ? __("Unfreeze Limits") : __("Freeze Limits"), () =>
			quality_one.call("freeze_spc_limits", { chart: frm.doc.name, freeze: frm.doc.limits_frozen ? 0 : 1 }).then(() => frm.reload_doc())
		);
		frm.add_custom_button(__("Add Subgroup"), () => frappe.new_doc("QMS SPC Subgroup", { chart: frm.doc.name, subgroup_time: frappe.datetime.now_datetime() }));
		frm.add_custom_button(__("Signals"), () => frappe.set_route("List", "QMS SPC Signal", { chart: frm.doc.name }), __("View"));
		frm.add_custom_button(__("Subgroups"), () => frappe.set_route("List", "QMS SPC Subgroup", { chart: frm.doc.name }), __("View"));
		if (frm.doc.capability_status) {
			frm.dashboard.set_headline(
				`${__("Cpk")} <b>${flt(frm.doc.cpk, 2)}</b> · ${quality_one.pill(frm.doc.capability_status)} · ${__("Open signals")}: <b>${frm.doc.open_signals || 0}</b>`
			);
		}
		quality_one.render_spc(frm.get_field("chart_html").$wrapper, frm.doc.name);
	},
});

quality_one.render_spc = (wrap, chart) => {
	wrap.html(`<div class="qo-muted">${__("Loading...")}</div>`);
	quality_one.call("spc_chart_data", { chart }).then((d) => {
		if (!d.points.length) {
			wrap.html(`<div class="qo-empty">${__("No subgroups yet. Decide inspection lots with readings for this item and characteristic, or add subgroups by hand.")}</div>`);
			return;
		}
		const labels = d.points.map((p, i) => `${i + 1}`);
		const marker = (label, value) => (value || value === 0 ? [{ label, value: flt(value, 6), options: { labelPos: "left" } }] : []);
		wrap.html(`
			<div class="qo-spc-location"></div>
			${d.chart_type === "p" ? "" : `<div class="qo-spc-spread"></div>`}
			<div class="qo-grid-2">
				<div class="qo-spc-hist"></div>
				<div class="qo-panel qo-spc-cap"></div>
			</div>
			<div class="qo-spc-flags qo-muted small"></div>`);
		const location = { name: d.chart_type === "p" ? __("Fraction defective") : d.chart_type === "I-MR" ? __("Individual") : __("Subgroup mean"), values: d.points.map((p) => flt(p.value, 6)) };
		const datasets = [location];
		let markers = [...marker("UCL", d.limits.ucl), ...marker("CL", d.limits.cl), ...marker("LCL", d.limits.lcl)];
		if (d.chart_type === "p") {
			datasets.push({ name: "UCL", values: d.points.map((p) => flt(p.ucl, 6)) });
			markers = marker("p̄", d.limits.cl);
		}
		new frappe.Chart(wrap.find(".qo-spc-location")[0], {
			title: d.chart_type === "p" ? __("p chart") : d.chart_type === "I-MR" ? __("Individuals") : __("X̄ chart"),
			type: "line",
			height: 240,
			data: { labels, datasets, yMarkers: markers },
			lineOptions: { dotSize: 4 },
			colors: ["#1d4ed8", "#dc2626"],
			axisOptions: { xIsSeries: 1 },
		});
		if (d.chart_type !== "p") {
			new frappe.Chart(wrap.find(".qo-spc-spread")[0], {
				title: d.chart_type === "I-MR" ? __("Moving range") : d.chart_type === "Xbar-S" ? __("S chart") : __("R chart"),
				type: "line",
				height: 180,
				data: {
					labels,
					datasets: [{ name: __("Spread"), values: d.points.map((p) => flt(p.spread, 6)) }],
					yMarkers: [...marker("UCL", d.limits.spread_ucl), ...marker("CL", d.limits.spread_cl)],
				},
				lineOptions: { dotSize: 4 },
				colors: ["#0891b2"],
				axisOptions: { xIsSeries: 1 },
			});
		}
		if (d.histogram.length) {
			new frappe.Chart(wrap.find(".qo-spc-hist")[0], {
				title: __("Distribution"),
				type: "bar",
				height: 200,
				data: {
					labels: d.histogram.map((b) => flt(b.from, 4)),
					datasets: [{ name: __("Readings"), values: d.histogram.map((b) => b.count) }],
				},
				colors: ["#64748b"],
			});
		}
		const c = d.capability;
		const spec = [d.spec.lsl != null ? `LSL ${d.spec.lsl}` : "", d.spec.target ? `${__("Target")} ${d.spec.target}` : "", d.spec.usl != null ? `USL ${d.spec.usl}` : ""].filter(Boolean).join(" · ");
		wrap.find(".qo-spc-cap").html(`
			<h5>${__("Capability")} ${c.status ? quality_one.pill(c.status) : ""}</h5>
			<div class="qo-muted small" style="margin-bottom:6px">${quality_one.e(spec || __("No specification limits"))}</div>
			<table class="qo-table">
				<tr><td>Cp</td><td class="num">${quality_one.num(c.cp, 2)}</td><td>Pp</td><td class="num">${quality_one.num(c.pp, 2)}</td></tr>
				<tr><td>Cpk</td><td class="num"><b>${quality_one.num(c.cpk, 2)}</b></td><td>Ppk</td><td class="num">${quality_one.num(c.ppk, 2)}</td></tr>
				<tr><td>${__("Mean")}</td><td class="num">${quality_one.num(c.mean, 4)}</td><td>${__("Expected PPM")}</td><td class="num">${quality_one.num(c.expected_ppm, 0)}</td></tr>
				<tr><td>σ ${__("within")}</td><td class="num">${quality_one.num(c.sigma_within, 5)}</td><td>σ ${__("overall")}</td><td class="num">${quality_one.num(c.sigma_overall, 5)}</td></tr>
			</table>
			<div class="qo-muted small">${d.frozen ? __("Limits are frozen.") : __("Limits follow the latest baseline.")}</div>`);
		const flagged = d.points
			.map((p, i) => (p.signals.length ? `${__("Point")} ${i + 1}${p.lot ? ` (${quality_one.e(p.lot)})` : ""}: ${p.signals.join(", ")}` : ""))
			.filter(Boolean);
		wrap.find(".qo-spc-flags").html(flagged.length ? `<b>${__("Signals")}</b> (L = ${__("location")}, S = ${__("spread")}): ${flagged.join(" · ")}` : __("No points break the selected rules."));
	});
};
