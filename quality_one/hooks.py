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
