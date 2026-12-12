app_name = "quality_one"
app_title = "QualityOne"
app_publisher = "Usama Abdullah"
app_description = "Manufacturing quality management on ERPNext: AQL inspection, quality holds, SPC, nonconformances, 8D CAPA, FMEA, supplier quality and gauge calibration"
app_email = "uabdullah425@gmail.com"
app_license = "MIT"
required_apps = ["frappe", "erpnext"]

add_to_apps_screen = [
	{
		"name": "quality_one",
		"logo": "/assets/quality_one/images/qualityone-logo.svg",
		"title": "QualityOne",
		"route": "/desk/qualityone",
		"has_permission": "quality_one.utils.roles.has_app_permission",
	}
]

# Assets
app_include_css = "/assets/quality_one/css/quality_one.css"
app_include_js = "/assets/quality_one/js/quality_one.js"
web_include_css = "/assets/quality_one/css/quality_one_web.css"

# Installation
after_install = "quality_one.install.after_install"
after_migrate = "quality_one.install.after_migrate"
before_uninstall = "quality_one.install.before_uninstall"
before_tests = "quality_one.install.before_tests"

# Quality sections and buttons on ERPNext forms
doctype_js = {
	"Purchase Receipt": "public/js/erpnext_quality.js",
	"Delivery Note": "public/js/erpnext_quality.js",
	"Stock Entry": "public/js/erpnext_quality.js",
	"Job Card": "public/js/erpnext_quality.js",
	"Batch": "public/js/erpnext_quality.js",
	"Item": "public/js/erpnext_quality.js",
	"Supplier": "public/js/erpnext_quality.js",
}

doc_events = {
	# lots for received goods, returns made by dispositions
	"Purchase Receipt": {
		"on_submit": "quality_one.utils.erpnext.on_purchase_receipt_submit",
		"on_cancel": "quality_one.utils.erpnext.on_purchase_receipt_cancel",
	},
	# held stock cannot leave its warehouse; lots for finished goods; disposition moves
	"Stock Entry": {
		"validate": "quality_one.utils.holds.check_stock_doc",
		"on_submit": "quality_one.utils.erpnext.on_stock_entry_submit",
		"on_cancel": "quality_one.utils.erpnext.on_stock_entry_cancel",
	},
	"Delivery Note": {
		"validate": "quality_one.utils.holds.check_stock_doc",
		"on_update": "quality_one.utils.erpnext.on_delivery_note_update",
		"before_submit": "quality_one.utils.erpnext.before_delivery_note_submit",
		"on_cancel": "quality_one.utils.erpnext.on_delivery_note_cancel",
		"on_trash": "quality_one.utils.erpnext.on_delivery_note_cancel",
	},
	"Sales Invoice": {"validate": "quality_one.utils.holds.check_stock_doc"},
	"Job Card": {
		"on_submit": "quality_one.utils.erpnext.on_job_card_submit",
		"on_cancel": "quality_one.utils.erpnext.on_job_card_cancel",
	},
	# the approved supplier list
	"Purchase Order": {"validate": "quality_one.utils.erpnext.check_purchase_order"},
}

# Lots, holds and dispositions point at ERPNext documents; they must not block deleting a cancelled one
ignore_links_on_delete = [
	"QMS Inspection Lot",
	"QMS Quality Hold",
	"QMS Nonconformance",
	"QMS NCR Disposition",
]

# The supplier answers corrective action requests here, through a link with a token
website_route_rules = [{"from_route": "/scar/<token>", "to_route": "scar"}]

scheduler_events = {
	# gauge status, supplier scorecards, CAPA, complaint, SCAR and calibration reminders
	"daily": ["quality_one.tasks.daily"],
}
