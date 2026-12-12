frappe.provide("quality_one");

// where the desk lives: /desk from Frappe v16, /app before
quality_one.desk = "/desk";

quality_one.COLORS = {
	Pending: "orange",
	"In Progress": "blue",
	Accepted: "green",
	Rejected: "red",
	Cancelled: "gray",
	Active: "red",
	Released: "green",
	Normal: "blue",
	Tightened: "orange",
	Reduced: "green",
	Discontinued: "red",
	Open: "orange",
	"Under Review": "blue",
	"Disposition Approved": "purple",
	Closed: "green",
	Investigating: "blue",
	Responded: "purple",
	Containment: "orange",
	"Root Cause": "orange",
	"Action Plan": "blue",
	Implementation: "blue",
	Verification: "purple",
	Draft: "gray",
	Sent: "blue",
	Approved: "green",
	Conditional: "yellow",
	Probation: "orange",
	Suspended: "red",
	Disqualified: "red",
	Calibrated: "green",
	"Due Soon": "yellow",
	Overdue: "red",
	Failed: "red",
	"Not Calibrated": "gray",
	Pass: "green",
	Fail: "red",
	Acceptable: "green",
	"Conditionally Acceptable": "yellow",
	"Not Acceptable": "red",
	Capable: "green",
	Marginal: "yellow",
	"Not Capable": "red",
	Critical: "red",
	Major: "orange",
	Minor: "yellow",
	Planned: "gray",
	Done: "green",
	High: "red",
	Medium: "orange",
	Low: "green",
	A: "green",
	B: "blue",
	C: "orange",
	D: "red",
};

quality_one.e = (value) => frappe.utils.escape_html(value == null ? "" : String(value));

quality_one.call = (method, args) => frappe.xcall(`quality_one.api.${method}`, args || {});

quality_one.num = (value, decimals = 3) => (value == null || value === "" ? "—" : format_number(value, null, decimals));

quality_one.pct = (value, decimals = 1) => (value == null ? "—" : `${flt(value, decimals)}%`);

quality_one.money = (value, currency) => format_currency(value || 0, currency || frappe.defaults.get_default("currency"));

quality_one.pill = (text, color) =>
	`<span class="indicator-pill ${color || quality_one.COLORS[text] || "gray"}">${quality_one.e(__(text))}</span>`;

quality_one.indicator = (status, field = "status") => [__(status), quality_one.COLORS[status] || "gray", `${field},=,${status}`];

quality_one.url = (doctype, name) => `${quality_one.desk}/${frappe.router.slug(doctype)}${name ? "/" + encodeURIComponent(name) : ""}`;

quality_one.link = (doctype, name, label) => `<a href="${quality_one.url(doctype, name)}">${quality_one.e(label || name)}</a>`;

quality_one.kpi = (label, value, color, href) => `
	<a class="qo-kpi ${color || ""}" ${href ? `href="${href}"` : ""}>
		<div class="qo-kpi-value">${value}</div>
		<div class="qo-kpi-label">${quality_one.e(label)}</div>
	</a>`;

quality_one.table = (columns, rows, empty) => {
	if (!rows.length) return `<div class="qo-empty">${quality_one.e(empty || __("Nothing here yet."))}</div>`;
	const head = columns.map((c) => `<th class="${c.num ? "num" : ""}">${quality_one.e(c.label)}</th>`).join("");
	const body = rows
		.map((r) => `<tr>${columns.map((c) => `<td class="${c.num ? "num" : ""}">${c.html ? c.html(r) : quality_one.e(r[c.field])}</td>`).join("")}</tr>`)
		.join("");
	return `<table class="qo-table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`;
};
