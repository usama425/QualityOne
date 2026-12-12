frappe.query_reports["QMS Lot Acceptance"] = {
	filters: [
		{ fieldname: "from_date", label: __("From"), fieldtype: "Date", default: frappe.datetime.add_days(frappe.datetime.get_today(), -90), reqd: 1 },
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "group_by", label: __("Group By"), fieldtype: "Select", options: "Item\nSupplier\nStage\nInspector\nMonth\nLot", default: "Item" },
		{ fieldname: "stage", label: __("Stage"), fieldtype: "Select", options: "\nIncoming\nIn-Process\nFinal\nOutgoing" },
		{ fieldname: "item", label: __("Item"), fieldtype: "Link", options: "Item" },
		{ fieldname: "supplier", label: __("Supplier"), fieldtype: "Link", options: "Supplier" },
		{ fieldname: "gauge", label: __("Gauge Used"), fieldtype: "Link", options: "QMS Gauge" },
	],
};
