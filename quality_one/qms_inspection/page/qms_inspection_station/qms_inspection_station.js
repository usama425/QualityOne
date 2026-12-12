frappe.pages["qms-inspection-station"].on_page_load = (wrapper) => {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Inspection Station"), single_column: false });
	wrapper.station = new quality_one.Station(page);
};

frappe.pages["qms-inspection-station"].on_page_show = (wrapper) => {
	const lot = frappe.route_options && frappe.route_options.lot;
	frappe.route_options = null;
	wrapper.station.refresh_list();
	if (lot) wrapper.station.open(lot);
};

quality_one.Station = class Station {
	constructor(page) {
		this.page = page;
		this.stage = page.add_field({
			fieldname: "stage",
			label: __("Stage"),
			fieldtype: "Select",
			options: ["", "Incoming", "In-Process", "Final", "Outgoing"].join("\n"),
			change: () => this.refresh_list(),
		});
		this.search = page.add_field({ fieldname: "search", label: __("Lot, item or batch"), fieldtype: "Data", change: () => this.refresh_list() });
		this.$list = $(`<div class="qo-station-list"></div>`).appendTo(page.sidebar);
		this.$main = $(`<div class="qo-station"><div class="qo-empty">${__("Pick a lot on the left, or scan its number into the search box.")}</div></div>`).appendTo(page.main);
		page.set_primary_action(__("Save"), () => this.save(false), "save");
		page.set_secondary_action(__("Save and Decide"), () => this.save(true));
		page.add_menu_item(__("Open Lot Form"), () => this.data && frappe.set_route("Form", "QMS Inspection Lot", this.data.lot.name));
		this.gauges = {};
	}

	refresh_list() {
		quality_one.call("station_lots", { stage: this.stage.get_value() || null, search: this.search.get_value() || null }).then((lots) => {
			const e = quality_one.e;
			this.$list.html(
				lots.length
					? lots
							.map(
								(l) => `<a class="list-group-item qo-lot-link" data-lot="${e(l.name)}" style="display:block;padding:8px 10px;border-bottom:1px solid var(--border-color)">
							<div><b>${e(l.name)}</b> ${quality_one.pill(l.status)}</div>
							<div class="small">${e(l.item_name || l.item)}${l.batch_no ? " · " + e(l.batch_no) : ""}</div>
							<div class="small qo-muted">${e(__(l.stage))} · ${quality_one.num(l.lot_qty, 2)} ${e(l.uom || "")} · ${__("{0} to inspect", [l.sample_size])}</div>
						</a>`
							)
							.join("")
					: `<div class="qo-empty">${__("No lots waiting.")}</div>`
			);
			this.$list.find(".qo-lot-link").on("click", (ev) => this.open($(ev.currentTarget).data("lot")));
			if (lots.length === 1 && this.search.get_value()) this.open(lots[0].name);
		});
	}

	open(lot) {
		quality_one.call("lot_sheet", { lot }).then((d) => {
			this.data = d;
			this.gauges = {};
			d.characteristics.forEach((c) => (this.gauges[c.characteristic] = c.gauge || ""));
			this.render();
		});
	}

	render() {
		const d = this.data;
		const e = quality_one.e;
		const l = d.lot;
		const max = Math.max(0, ...d.characteristics.map((c) => cint(c.sample_size)));
		const editable = l.can_write;
		const head = d.characteristics
			.map(
				(c, i) => `<th>${e(c.characteristic)} ${quality_one.pill(c.defect_class)}
				<span class="qo-spec">${e(c.spec)} · n=${c.sample_size}${c.sampling === "Fixed" ? " " + __("(fixed)") : ""}</span>
				${c.type !== "Attribute" ? `<span class="qo-spec"><select class="qo-gauge" data-i="${i}" ${editable ? "" : "disabled"}><option value="">${__("Gauge...")}</option></select></span>` : ""}</th>`
			)
			.join("");
		let body = "";
		for (let u = 1; u <= max; u++) {
			body += `<tr><td class="sample">${u}</td>`;
			d.characteristics.forEach((c, i) => {
				const key = `${u}|${c.characteristic}`;
				const r = d.readings[key] || {};
				if (u > cint(c.sample_size)) {
					body += `<td class="qo-muted">·</td>`;
				} else if (c.type === "Attribute") {
					body += `<td data-key="${e(key)}" data-i="${i}"><select class="qo-cell" ${editable ? "" : "disabled"}>
						<option value=""></option><option value="Pass" ${r.result === "Pass" ? "selected" : ""}>${__("Pass")}</option><option value="Fail" ${r.result === "Fail" ? "selected" : ""}>${__("Fail")}</option></select></td>`;
				} else {
					const v = r.value === undefined || r.value === null ? "" : r.value;
					body += `<td data-key="${e(key)}" data-i="${i}"><input class="qo-cell" type="number" step="any" value="${e(v)}" ${editable ? "" : "disabled"}></td>`;
				}
			});
			body += "</tr>";
		}
		const classes = Object.entries(l.classes)
			.map(([cls, p]) => `<tr><td>${quality_one.pill(cls)}</td><td>${p.n}</td><td>${p.ac}</td><td>${p.re}</td><td class="qo-found" data-cls="${cls}">0</td></tr>`)
			.join("");
		this.$main.html(`
			<div class="qo-station-head">
				<span class="qo-lot-title">${e(l.name)}</span>
				${quality_one.pill(l.status)}
				<span>${e(l.item_name || l.item)}${l.batch_no ? " · " + __("Batch") + " " + e(l.batch_no) : ""}</span>
				<span class="qo-muted">${e(__(l.stage))} · ${__("Lot")} ${quality_one.num(l.lot_qty, 2)} ${e(l.uom || "")}${l.supplier ? " · " + e(l.supplier) : ""}</span>
				<span class="qo-muted">${e(l.sampling_method || "")}${l.code_letter ? " · " + __("code {0}", [l.code_letter]) : ""} · ${e(__(l.severity || ""))}</span>
			</div>
			<div class="qo-grid-2">
				<table class="qo-plan"><thead><tr><th>${__("Class")}</th><th>n</th><th>Ac</th><th>Re</th><th>${__("Found")}</th></tr></thead><tbody>${classes}</tbody></table>
				<div class="qo-verdict open"></div>
			</div>
			<div class="qo-grid-wrap"><table class="qo-readings"><thead><tr><th>${__("Unit")}</th>${head}</tr></thead><tbody>${body}</tbody></table></div>`);
		this.fill_gauges();
		this.$main.find(".qo-cell").on("input change", () => this.judge());
		this.$main.find("input.qo-cell").on("keydown", (ev) => {
			if (ev.key !== "Enter") return;
			ev.preventDefault();
			const td = $(ev.target).closest("td");
			const next = td.closest("tr").next().find(`td[data-i="${td.data("i")}"] .qo-cell`);
			if (next.length) next.focus().select();
		});
		this.judge();
	}

	fill_gauges() {
		quality_one.call("usable_gauges").then((gauges) => {
			this.$main.find(".qo-gauge").each((_, el) => {
				const c = this.data.characteristics[$(el).data("i")];
				gauges.forEach((g) => $(el).append(`<option value="${quality_one.e(g.name)}">${quality_one.e(g.gauge_name)} (${quality_one.e(g.name)})</option>`));
				$(el).val(this.gauges[c.characteristic] || "");
				$(el).on("change", () => (this.gauges[c.characteristic] = $(el).val()));
			});
		});
	}

	cell_ok(c, value) {
		if (c.type === "Attribute") return value === "" ? null : value === "Pass";
		if (value === "" || value === null || isNaN(value)) return null;
		const v = flt(value);
		if (c.has_lsl && v < flt(c.lsl)) return false;
		if (c.has_usl && v > flt(c.usl)) return false;
		return true;
	}

	judge() {
		const d = this.data;
		const bad = {};
		let missing = 0;
		let fixed_fail = 0;
		const failed_fixed = new Set();
		this.$main.find("td[data-key]").each((_, td) => {
			const $td = $(td);
			const c = d.characteristics[$td.data("i")];
			const unit = cint(String($td.data("key")).split("|")[0]);
			const value = $td.find(".qo-cell").val();
			const ok = this.cell_ok(c, value);
			$td.toggleClass("ok", ok === true).toggleClass("bad", ok === false);
			if (ok === null) missing++;
			if (ok === false) {
				if (c.sampling === "Fixed") failed_fixed.add(c.characteristic);
				else {
					const plan = d.lot.classes[c.defect_class];
					if (plan && unit <= plan.n) (bad[c.defect_class] = bad[c.defect_class] || new Set()).add(unit);
				}
			}
		});
		fixed_fail = failed_fixed.size;
		let reject = fixed_fail > 0;
		Object.entries(d.lot.classes).forEach(([cls, p]) => {
			const found = bad[cls] ? bad[cls].size : 0;
			this.$main.find(`.qo-found[data-cls="${cls}"]`).text(found).toggleClass("qo-fail", found >= p.re);
			if (found >= p.re) reject = true;
		});
		const $v = this.$main.find(".qo-verdict").removeClass("accept reject open");
		if (reject) $v.addClass("reject").text(__("Reject: the lot can be decided now."));
		else if (!missing) $v.addClass("accept").text(__("Accept: every reading is in and every class is within its acceptance number."));
		else $v.addClass("open").text(__("{0} reading(s) to go", [missing]));
	}

	collect() {
		const rows = [];
		this.$main.find("td[data-key]").each((_, td) => {
			const $td = $(td);
			const c = this.data.characteristics[$td.data("i")];
			const [unit, characteristic] = String($td.data("key")).split(/\|(.+)/);
			const value = $td.find(".qo-cell").val();
			if (value === "" || value === null) return;
			rows.push(c.type === "Attribute" ? { sample_no: cint(unit), characteristic, result: value } : { sample_no: cint(unit), characteristic, value: flt(value) });
		});
		return rows;
	}

	save(submit) {
		if (!this.data || !this.data.lot.can_write) return;
		const go = () =>
			frappe
				.call({
					method: "quality_one.api.save_readings",
					args: { lot: this.data.lot.name, readings: this.collect(), gauges: this.gauges, submit: submit ? 1 : 0 },
					freeze: true,
				})
				.then((r) => {
					this.data = r.message;
					this.render();
					this.refresh_list();
					frappe.show_alert({ message: submit ? __("Lot {0}: {1}", [this.data.lot.name, __(this.data.lot.status)]) : __("Saved"), indicator: submit ? (this.data.lot.status === "Accepted" ? "green" : "red") : "blue" });
				});
		if (submit) frappe.confirm(__("Decide lot {0} now? A decided lot cannot be edited.", [this.data.lot.name]), go);
		else go();
	}
};
