frappe.pages["qms-cockpit"].on_page_load = (wrapper) => {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Quality Cockpit"), single_column: true });
	wrapper.cockpit = new quality_one.Cockpit(page);
	page.set_primary_action(__("Refresh"), () => wrapper.cockpit.load(), "refresh");
	page.add_inner_button(__("Inspection Station"), () => frappe.set_route("qms-inspection-station"));
	page.add_inner_button(__("Nonconformances"), () => frappe.set_route("List", "QMS Nonconformance"));
	page.add_inner_button(__("CAPA"), () => frappe.set_route("List", "QMS CAPA"));
};

frappe.pages["qms-cockpit"].on_page_show = (wrapper) => wrapper.cockpit && wrapper.cockpit.load();

quality_one.Cockpit = class Cockpit {
	constructor(page) {
		this.page = page;
		this.$root = $("<div></div>").appendTo(page.main);
	}

	load() {
		quality_one.call("cockpit").then((d) => this.render(d));
	}

	render(d) {
		const k = d.kpis;
		const kpi = quality_one.kpi;
		const list = (doctype, q) => `${quality_one.url(doctype)}${q ? "?" + q : ""}`;
		const e = quality_one.e;
		const L = d.lists;
		this.$root.html(`
			<div class="qo-kpis">
				${kpi(__("Lots to Inspect"), k.pending_lots, k.pending_lots ? "orange" : "", list("QMS Inspection Lot", "docstatus=0"))}
				${kpi(__("Lot Acceptance (30 days)"), k.lot_acceptance == null ? "—" : `${k.lot_acceptance}%`, k.lot_acceptance != null && k.lot_acceptance < 95 ? "red" : "green", `${quality_one.desk}/query-report/QMS Lot Acceptance`)}
				${kpi(__("Active Holds"), k.active_holds, k.active_holds ? "red" : "", list("QMS Quality Hold", "status=Active"))}
				${kpi(__("Open NCRs"), `${k.open_ncrs}${k.critical_ncrs ? ` <small>(${k.critical_ncrs} ${__("critical")})</small>` : ""}`, k.critical_ncrs ? "red" : "", `${quality_one.desk}/query-report/QMS NCR Aging`)}
				${kpi(__("Cost of Poor Quality (month)"), quality_one.money(k.copq_month, k.currency), k.copq_month ? "orange" : "", `${quality_one.desk}/query-report/QMS Cost of Poor Quality`)}
				${kpi(__("Open CAPAs"), k.open_capas, "blue", list("QMS CAPA"))}
				${kpi(__("Overdue CAPA Actions"), k.overdue_actions, k.overdue_actions ? "red" : "green", `${quality_one.desk}/query-report/QMS CAPA Tracker`)}
				${kpi(__("Open Complaints"), `${k.complaints_open}${k.complaints_overdue ? ` <small>(${k.complaints_overdue} ${__("late")})</small>` : ""}`, k.complaints_overdue ? "red" : "", list("QMS Customer Complaint"))}
				${kpi(__("SCARs Overdue"), k.scars_overdue, k.scars_overdue ? "red" : "green", list("QMS Supplier Corrective Action", "status=Sent"))}
				${kpi(__("Gauges Overdue / Due"), `${k.gauges_overdue} / ${k.gauges_due}`, k.gauges_overdue ? "red" : k.gauges_due ? "orange" : "green", `${quality_one.desk}/query-report/QMS Calibration Schedule`)}
				${kpi(__("Open SPC Signals"), k.spc_signals, k.spc_signals ? "orange" : "green", list("QMS SPC Signal"))}
				${kpi(__("Charts Not Capable"), k.not_capable, k.not_capable ? "red" : "green", `${quality_one.desk}/query-report/QMS Process Capability`)}
			</div>
			<div class="qo-grid-2">
				<div class="qo-panel"><h5>${__("Lots decided per week")}</h5><div class="qo-weeks"></div></div>
				<div class="qo-panel"><h5>${__("Top defects (90 days)")}</h5><div class="qo-pareto"></div></div>
			</div>
			<div class="qo-grid-2">
				<div class="qo-panel"><h5>${__("Waiting for inspection")}</h5>${quality_one.table(
					[
						{ label: __("Lot"), html: (r) => quality_one.link("QMS Inspection Lot", r.name) },
						{ label: __("Item"), field: "item_name" },
						{ label: __("Stage"), html: (r) => e(__(r.stage)) },
						{ label: __("Qty"), num: 1, html: (r) => quality_one.num(r.lot_qty, 2) },
						{ label: __("Since"), html: (r) => e(frappe.datetime.prettyDate(r.creation)) },
					],
					L.pending_lots,
					__("No lots waiting.")
				)}</div>
				<div class="qo-panel"><h5>${__("Open nonconformances")}</h5>${quality_one.table(
					[
						{ label: __("NCR"), html: (r) => quality_one.link("QMS Nonconformance", r.name) },
						{ label: __("Title"), field: "title" },
						{ label: __("Severity"), html: (r) => quality_one.pill(r.severity) },
						{ label: __("Status"), html: (r) => quality_one.pill(r.status) },
					],
					L.open_ncrs,
					__("No open nonconformances.")
				)}</div>
			</div>
			<div class="qo-grid-3">
				<div class="qo-panel"><h5>${__("Overdue CAPA actions")}</h5>${quality_one.table(
					[
						{ label: __("CAPA"), html: (r) => quality_one.link("QMS CAPA", r.capa) },
						{ label: __("Action"), field: "description" },
						{ label: __("Owner"), html: (r) => e(frappe.user.full_name(r.owner_user)) },
						{ label: __("Due"), html: (r) => e(frappe.datetime.str_to_user(r.due_date)) },
					],
					L.overdue_actions,
					__("Nothing overdue.")
				)}</div>
				<div class="qo-panel"><h5>${__("Gauges to calibrate")}</h5>${quality_one.table(
					[
						{ label: __("Gauge"), html: (r) => quality_one.link("QMS Gauge", r.name, r.gauge_name) },
						{ label: __("Status"), html: (r) => quality_one.pill(r.calibration_status) },
						{ label: __("Due"), html: (r) => e(r.next_due ? frappe.datetime.str_to_user(r.next_due) : "—") },
					],
					L.gauges,
					__("All gauges are calibrated.")
				)}</div>
				<div class="qo-panel"><h5>${__("Supplier grades")}</h5>${quality_one.table(
					[
						{ label: __("Supplier"), html: (r) => quality_one.link("Supplier", r.supplier, r.supplier_name) },
						{ label: __("Grade"), html: (r) => quality_one.pill(r.grade) },
						{ label: __("Score"), num: 1, html: (r) => quality_one.num(r.score, 1) },
						{ label: "PPM", num: 1, html: (r) => quality_one.num(r.ppm, 0) },
					],
					L.suppliers,
					__("No scorecards yet.")
				)}</div>
			</div>
			<div class="qo-panel"><h5>${__("Open SPC signals")}</h5>${quality_one.table(
				[
					{ label: __("Signal"), html: (r) => quality_one.link("QMS SPC Signal", r.name) },
					{ label: __("Chart"), html: (r) => quality_one.link("QMS SPC Chart", r.chart) },
					{ label: __("Rule"), field: "rule_text" },
					{ label: __("Detected"), html: (r) => e(frappe.datetime.prettyDate(r.detected_on)) },
				],
				L.signals,
				__("No open signals.")
			)}</div>`);
		if (d.weeks.length) {
			new frappe.Chart(this.$root.find(".qo-weeks")[0], {
				type: "bar",
				height: 220,
				barOptions: { stacked: 1 },
				data: {
					labels: d.weeks.map((w) => frappe.datetime.str_to_user(w.first_day)),
					datasets: [
						{ name: __("Accepted"), values: d.weeks.map((w) => w.accepted || 0) },
						{ name: __("Rejected"), values: d.weeks.map((w) => w.rejected || 0) },
					],
				},
				colors: ["#16a34a", "#dc2626"],
			});
		} else {
			this.$root.find(".qo-weeks").html(`<div class="qo-empty">${__("No lots decided yet.")}</div>`);
		}
		if (d.pareto.length) {
			new frappe.Chart(this.$root.find(".qo-pareto")[0], {
				type: "axis-mixed",
				height: 220,
				data: {
					labels: d.pareto.map((p) => p.label),
					datasets: [
						{ name: __("Count"), chartType: "bar", values: d.pareto.map((p) => p.count) },
						{ name: __("Cumulative %"), chartType: "line", values: d.pareto.map((p) => flt(p.cumulative_pct, 1)) },
					],
				},
				colors: ["#f59e0b", "#1d4ed8"],
			});
		} else {
			this.$root.find(".qo-pareto").html(`<div class="qo-empty">${__("No defects recorded.")}</div>`);
		}
	}
};
