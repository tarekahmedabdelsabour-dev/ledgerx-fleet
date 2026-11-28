"""Demo data for the Fleet app: vehicles, drivers, documents, trips, fuel, workshop jobs, driver expenses and custody, a rental
(hand-over and return), fines, incidents, GPS positions and driver incentives, in the Egypt and Saudi companies.

    bench --site mysite.localhost execute ledgerx_fleet.demo.run

Run ledgerx.demo.foundation first (companies, cost centers, employees, customers, items). Take a backup first.
(The package ledgerx_fleet.demo also holds the older 'Nile Transport' loader, ledgerx_fleet.demo.loader.load; this script is independent of it.)
Idempotent: every record is looked up by its natural key before it is created. Every step commits on its own and reports its result;
failures are logged in Error Log under titles starting 'Demo fleet'. Run as Administrator (bench execute does): driver expenses are
approved here, which only a Fleet Manager or System Manager may do.
Drivers are existing foundation employees of the branch (nothing on them is changed). Fleet Settings are filled only where empty; a
company, cost center, trip and rental items and the incentive rate. When automatic journal entries are switched on in Fleet Settings
and their accounts belong to another company, the records that would post are left as drafts or pending instead of failing.
Every event of a vehicle (daily logs, trips, fuel, workshop, rental) is placed on one odometer timeline, oldest first, so the readings
only ever go up. GPS positions go through ledgerx_fleet.api.gps.ingest (the token check is bypassed for the run, nothing else).
"""
import frappe
from frappe.utils import add_days, add_to_date, get_datetime, get_first_day, getdate, nowdate, now_datetime

from ledgerx.shared import run_each

EGYPT, SAUDI = "LedgerX Egypt", "LedgerX Saudi"
ABBR = {EGYPT: "LXE", SAUDI: "LXS"}
MARK = "Demo fleet"

# --- master data -------------------------------------------------------------
SUPPLIERS = ["Al Amal Auto Workshop", "Gulf Tyre and Battery Center"]
PARTS = [("LX-FLT-OIL5L", "Engine Oil 5 L", 650), ("LX-FLT-OILFLT", "Oil Filter", 180), ("LX-FLT-BRAKE", "Brake Pad Set", 900),
	("LX-FLT-TIRE", "Truck Tire 315/80 R22.5", 9500)]
PLANS = {
	"LX Heavy Truck Service": ("Heavy Truck", [("Engine oil and filter change", "Oil and Filters", 15000, 180, 1200),
		("Brake inspection", "Brakes", 30000, 365, 1500), ("Tire check and rotation", "Tires", 20000, 180, 600), ("Full inspection", "Inspection", 60000, 365, 2500)]),
	"LX Light Vehicle Service": (None, [("Engine oil and filter change", "Oil and Filters", 10000, 180, 450),
		("Brake inspection", "Brakes", 40000, 365, 800), ("Tire check", "Tires", 30000, 365, 400), ("General inspection", "Inspection", 20000, 365, 300)]),
}
HEAVY, LIGHT = "LX Heavy Truck Service", "LX Light Vehicle Service"

# key: (company, branch, license no, mobile, license days to expiry)
DRIVERS = {
	"D1": (EGYPT, "Cairo", "EG-DL-48213", "+20 100 345 2201", 900), "D2": (EGYPT, "Cairo", "EG-DL-48977", "+20 112 678 4402", 640),
	"D3": (EGYPT, "Alexandria", "EG-DL-51340", "+20 122 908 1103", 820), "D4": (EGYPT, "Giza", "EG-DL-52618", "+20 101 552 7704", 25),
	"SD1": (SAUDI, "Riyadh", "SA-DL-1087421", "+966 50 331 2201", 1100), "SD2": (SAUDI, "Riyadh", "SA-DL-1087955", "+966 55 478 3302", 760),
	"SD3": (SAUDI, "Jeddah", "SA-DL-1102388", "+966 54 219 5503", 540), "SD4": (SAUDI, "Dammam", "SA-DL-1119064", "+966 56 740 6604", 980),
}
# key: company, branch, plate, make, model, year, type, fuel, base odometer, value, color, plan, tank, payload, ownership, driver, wmi, insurer
VEHICLES = {
	"E1": (EGYPT, "Cairo", "س ص ع 1573", "Mercedes-Benz", "Actros 1844", 2021, "Heavy Truck", "Diesel", 142000, 4200000, "White", HEAVY, 400, 18000, "Owned", "D1", "WDB", "Misr Insurance"),
	"E2": (EGYPT, "Alexandria", "ن ه و 2086", "Volvo", "FH 460", 2020, "Heavy Truck", "Diesel", 215000, 4600000, "Blue", HEAVY, 450, 20000, "Owned", "D3", "YV2", "Misr Insurance"),
	"E3": (EGYPT, "Giza", "ك ل م 7312", "Isuzu", "NPR", 2022, "Light Truck", "Diesel", 88000, 1100000, "White", LIGHT, 100, 3500, "Owned", "D4", "JAA", "Misr Insurance"),
	"E4": (EGYPT, "Cairo", "ح ج د 6459", "Toyota", "Hilux", 2023, "Pickup", "Diesel", 46000, 1250000, "Silver", LIGHT, 80, 1000, "Leased", "D2", "MR0", "Misr Insurance"),
	"E5": (EGYPT, "Cairo", "ر ز ط 3394", "Toyota", "Corolla", 2024, "Sedan", "Petrol", 19000, 1050000, "Grey", LIGHT, 50, 0, "Owned", None, "JTD", "Misr Insurance"),
	"E6": (EGYPT, "Alexandria", "ف ق ي 8120", "Hyundai", "Elantra", 2022, "Sedan", "Petrol", 61000, 880000, "Black", LIGHT, 50, 0, "Owned", None, "KMH", "Misr Insurance"),
	"S1": (SAUDI, "Riyadh", "أ ك ل 4412", "Mercedes-Benz", "Actros 1845", 2022, "Heavy Truck", "Diesel", 168000, 520000, "White", HEAVY, 400, 18000, "Owned", "SD1", "WDB", "Tawuniya"),
	"S2": (SAUDI, "Jeddah", "د ر ب 9087", "Isuzu", "FTR", 2021, "Light Truck", "Diesel", 97000, 190000, "White", LIGHT, 100, 4500, "Owned", "SD3", "JAA", "Tawuniya"),
	"S3": (SAUDI, "Riyadh", "ص ح ن 3365", "Toyota", "Hilux", 2023, "Pickup", "Diesel", 52000, 125000, "White", LIGHT, 80, 1000, "Leased", "SD2", "MR0", "Tawuniya"),
	"S4": (SAUDI, "Riyadh", "هـ و ا 1824", "Hyundai", "Sonata", 2024, "Sedan", "Petrol", 14000, 105000, "Silver", LIGHT, 60, 0, "Owned", None, "KMH", "Tawuniya"),
	"S5": (SAUDI, "Dammam", "ط م ز 7750", "Toyota", "Hiace", 2022, "Van", "Diesel", 73000, 135000, "White", LIGHT, 70, 1200, "Owned", "SD4", "JTF", "Tawuniya"),
}
# vehicle -> {document type: days to expiry}; the others get the default
STD_DOCS = {"Vehicle Registration": 210, "Vehicle Insurance": 160, "Technical Inspection": 250}
DOC_EXCEPTIONS = {("E3", "Vehicle Insurance"): 18, ("E6", "Technical Inspection"): -12, ("S2", "Vehicle Registration"): 40, ("E2", "Vehicle Insurance"): 55}
DRIVER_EXTRA_DOCS = {"D3": ("Medical Certificate", 140), "SD2": ("Medical Certificate", 60), "D1": ("Medical Certificate", 200)}
# serial, brand, size, vehicle, position, cost
TIRES = [("LX-TY-0001", "Bridgestone", "315/80 R22.5", "E1", "Front Left", 9500), ("LX-TY-0002", "Bridgestone", "315/80 R22.5", "E1", "Front Right", 9500),
	("LX-TY-0003", "Michelin", "315/80 R22.5", "E1", "Rear Left", 10200), ("LX-TY-0004", "Michelin", "315/80 R22.5", "E1", "Rear Right", 10200),
	("LX-TY-0005", "Bridgestone", "315/80 R22.5", None, None, 9500), ("LX-TY-0006", "Michelin", "315/80 R22.5", "S1", "Front Left", 2600)]
GPS_VEHICLES = ["E1", "E2", "E3", "S1", "S2", "S3"]

# vehicle, driver, type, customer, origin, destination, days ago (negative = ahead), start hour, hours, km, basis, rate, kg, cargo, state, [(expense type, text, amount)]
TRIPS = [
	("E1", "D1", "Customer Haulage", "Delta Trading", "Cairo", "Alexandria", 25, 6, 9, 220, "Fixed", 9500, 14000, "Packaged food, 24 pallets", "done", [("Toll", "Desert road toll", 120), ("Driver Allowance", "Trip allowance", 250)]),
	("E2", "D3", "Customer Haulage", "Atlas Motors", "Alexandria", "Cairo", 17, 7, 9, 220, "Per Ton", 520, 17500, "Spare parts and tires", "done", [("Toll", "Road toll", 120), ("Driver Allowance", "Trip allowance", 250)]),
	("E1", "D1", "Customer Haulage", "Nile Retail", "Cairo", "Assiut", 12, 5, 12, 375, "Per Km", 24, 16000, "Retail goods, mixed pallets", "done", [("Toll", "Road toll", 180), ("Driver Allowance", "Overnight allowance", 400)]),
	("E3", "D4", "Customer Haulage", "Sunrise Schools", "Giza", "Fayoum", 9, 8, 6, 100, "Fixed", 3800, 2800, "School furniture", "done", [("Driver Allowance", "Trip allowance", 150)]),
	("E4", "D2", "Internal", None, "Cairo", "Ain Sokhna", 6, 8, 8, 130, "Fixed", 0, 600, "Samples and documents", "done", [("Toll", "Road toll", 60), ("Parking", "Parking", 30)]),
	("E1", "D1", "Customer Haulage", "Delta Trading", "Cairo", "Port Said", 0, 6, 11, 330, "Fixed", 12500, 15000, "Frozen food, refrigerated", "transit", [("Toll", "Road toll", 140)]),
	("E2", "D3", "Customer Haulage", "Nile Retail", "Alexandria", "Damietta", -2, 7, 8, 260, "Fixed", 7800, 12000, "Household goods", "planned", []),
	("S1", "SD1", "Customer Haulage", "Gulf Supplies", "Riyadh", "Dammam", 21, 5, 9, 400, "Per Km", 4.2, 15000, "Building materials", "done", [("Driver Allowance", "Trip allowance", 120), ("Parking", "Parking at the port", 20)]),
	("S1", "SD1", "Customer Haulage", "Horizon Clinics", "Riyadh", "Jeddah", 11, 4, 22, 950, "Fixed", 6800, 9000, "Medical supplies", "done", [("Driver Allowance", "Two-day allowance", 300)]),
	("S2", "SD3", "Customer Haulage", "Pearl Hospitality", "Jeddah", "Makkah", 8, 9, 5, 80, "Fixed", 1200, 2500, "Hotel linen and supplies", "done", [("Parking", "Parking", 15)]),
	("S3", "SD2", "Internal", None, "Riyadh", "Al Kharj", 5, 8, 5, 80, "Fixed", 0, 400, "Branch documents", "done", []),
	("S5", "SD4", "Customer Haulage", "Horizon Clinics", "Dammam", "Al Khobar", 3, 9, 4, 30, "Fixed", 650, 800, "Lab equipment", "done", []),
	("S1", "SD1", "Customer Haulage", "Gulf Supplies", "Riyadh", "Buraydah", 0, 6, 9, 330, "Fixed", 4200, 14000, "Packaged goods", "transit", [("Driver Allowance", "Trip allowance", 120)]),
]
# vehicle, days ago, litres, rate per litre, km since the previous event
FUEL = [
	("E1", 28, 260, 17.5, 150), ("E1", 18, 310, 17.5, 80), ("E1", 8, 290, 17.5, 60), ("E2", 20, 330, 17.5, 120), ("E2", 10, 300, 17.5, 90),
	("E3", 15, 70, 17.5, 140), ("E3", 5, 65, 17.5, 90), ("E4", 14, 55, 17.5, 110), ("E4", 4, 50, 17.5, 70),
	("E5", 20, 38, 19.25, 120), ("E5", 3, 35, 19.25, 60), ("E6", 30, 40, 19.25, 200),
	("S1", 24, 300, 1.66, 100), ("S1", 14, 340, 1.66, 120), ("S1", 6, 280, 1.66, 60), ("S2", 12, 80, 1.66, 140), ("S2", 4, 70, 1.66, 100),
	("S3", 9, 60, 1.66, 130), ("S3", 2, 55, 1.66, 60), ("S4", 18, 45, 2.18, 100), ("S5", 10, 60, 1.66, 120), ("S5", 2, 52, 1.66, 60),
]
# vehicle, type, priority, state, days ago it started, days it took, problem, tasks [(text, cost)], parts [(item, qty)], other cost, supplier
WORK_ORDERS = [
	("E1", "Preventive", "Medium", "done", 30, 1, "Scheduled 15,000 km service", [("Engine oil and filter change", 1200), ("Greasing and fluid top-up", 400)], [("LX-FLT-OIL5L", 3), ("LX-FLT-OILFLT", 2)], 0, SUPPLIERS[0]),
	("E2", "Tire", "High", "done", 20, 1, "Two front tires worn below the limit", [("Fit and balance two tires", 500)], [("LX-FLT-TIRE", 2)], 0, SUPPLIERS[1]),
	("E3", "Corrective", "High", "done", 14, 2, "Brake noise and long stopping distance", [("Replace front brake pads", 700), ("Bleed the brake system", 250)], [("LX-FLT-BRAKE", 1)], 150, SUPPLIERS[0]),
	("E6", "Corrective", "Medium", "progress", 2, 0, "Gearbox noise when shifting to third", [("Gearbox diagnosis", 600)], [], 0, SUPPLIERS[0]),
	("S1", "Preventive", "Medium", "done", 28, 1, "Scheduled 15,000 km service", [("Engine oil and filter change", 260), ("Air filter replacement", 90)], [("LX-FLT-OIL5L", 3), ("LX-FLT-OILFLT", 2)], 0, SUPPLIERS[1]),
	("S2", "Corrective", "Medium", "done", 10, 1, "Air conditioning not cooling", [("Recharge gas and replace compressor belt", 380)], [], 120, SUPPLIERS[1]),
	("S3", "Inspection", "Low", "done", 6, 0, "Annual periodic inspection (Fahas)", [("Inspection and report", 150)], [], 0, SUPPLIERS[1]),
]
# vehicle, customer, days ago it starts, days long, daily rate, free km per day, extra km rate, state, km driven, damage charges, discount, deposit
RENTALS = [
	("E5", "Nile Retail", 12, 7, 650, 200, 2.5, "returned", 2150, 0, 0, 3000),
	("S4", "Pearl Hospitality", 2, 5, 140, 250, 0.5, "active", 0, 0, 0, 500),
	("E5", "Delta Trading", -4, 5, 650, 200, 2.5, "reserved", 0, 0, 0, 3000),
]
# driver, vehicle, days ago, category, amount, paid from, litres, final status, text, rejection reason
EXPENSES = [
	("D1", "E1", 3, "Toll", 120, "Custody", 0, "Approved", "Toll gates, Cairo to Port Said road", ""),
	("D1", "E1", 2, "Fuel", 3150, "Custody", 180, "Approved", "Diesel top-up at Ain Sokhna station", ""),
	("D2", "E4", 2, "Parking", 40, "Custody", 0, "Pending", "Parking at the client site", ""),
	("D3", "E2", 4, "Maintenance", 250, "Personal", 0, "Pending", "Puncture repair on the road", ""),
	("D4", "E3", 3, "Wash", 150, "Custody", 0, "Rejected", "Truck wash", "No receipt attached"),
	("SD1", "S1", 2, "Fuel", 410, "Custody", 247, "Approved", "Diesel at the Riyadh ring road station", ""),
	("SD3", "S2", 2, "Parking", 15, "Custody", 0, "Pending", "Parking at the Makkah delivery", ""),
	("SD2", "S3", 3, "Other", 60, "Personal", 0, "Approved", "Car wash and cabin freshener", ""),
]
# driver, days ago, type, amount
CUSTODY = [("D1", 20, "Advance", 2000), ("D2", 20, "Advance", 1000), ("D3", 20, "Advance", 1500), ("D4", 20, "Advance", 1000), ("D3", 3, "Reimbursement", 250),
	("SD1", 20, "Advance", 800), ("SD2", 20, "Advance", 500), ("SD3", 20, "Advance", 500), ("SD4", 20, "Advance", 500), ("D1", 1, "Return", 300)]
# vehicle, days ago, violation, amount, authority, responsibility, status, number
FINES = [
	("E1", 18, "Exceeding the speed limit (radar)", 400, "Egyptian Traffic Police", "Driver", "Unpaid", "TP-2611-48213"),
	("E5", 9, "Parking in a prohibited area", 150, "Cairo Traffic Department", "Customer", "Unpaid", "TP-2611-51907"),
	("S1", 15, "Exceeding the speed limit (Saher)", 300, "Saher - General Department of Traffic", "Company", "Unpaid", "SAHER-8812-2611"),
	("S2", 7, "Using the wrong lane", 150, "Saher - General Department of Traffic", "Driver", "Appealed", "SAHER-9034-2611"),
]
# vehicle, days ago, type, severity, fault, text, claim status, claim no, claimed, deductible, insurer, place
INCIDENTS = [
	("E2", 16, "Collision", "Minor", "Third Party", "A microbus hit the rear bumper at a junction on the Alexandria desert road. No injuries.", "Filed", "MISR-CL-2611-0417", 22000, 2000, "Misr Insurance", "Alexandria Desert Road"),
	("S2", 12, "Breakdown", "Moderate", "Unknown", "The truck stopped on the Jeddah to Makkah road with an overheated engine; towed to the workshop.", "", "", 0, 0, "Tawuniya", "Makkah Road, Jeddah"),
]
# device key -> route points (lat, lng), speed range, ends parked
ROUTES = {
	"E1": ([(30.0444, 31.2357), (30.1380, 31.4800), (30.2560, 31.7400), (30.4300, 31.9500), (30.5965, 32.2715)], 70, False),
	"E2": ([(31.2001, 29.9187), (31.2005, 29.9190)], 0, True),
	"E3": ([(30.0131, 31.2089), (30.0140, 31.2095)], 0, True),
	"S1": ([(24.7136, 46.6753), (25.0500, 46.2000), (25.5000, 45.4000), (26.0000, 44.6000), (26.3260, 43.9750)], 82, False),
	"S2": ([(21.4858, 39.1925), (21.4870, 39.1930)], 0, True),
	"S3": ([(24.6877, 46.7219), (24.6880, 46.7225)], 0, True),
}

_ODO = {}


class _T(tuple):
	"""A data row that prints short (the item is part of the Error Log title)."""
	def __str__(self):
		return " ".join(str(x) for x in self[:3])[:50]


class _Ev:
	"""One event on a vehicle's timeline; prints short so the Error Log title stays within its length."""
	def __init__(self, ago, order, kind, vk, data):
		self.ago, self.order, self.kind, self.vk, self.data = ago, order, kind, vk, data

	def __str__(self):
		return f"{self.kind} {self.vk} {self.ago}d"


def _say(msg):
	print(msg)


def _insert(doc):
	return frappe.get_doc(doc).insert(ignore_permissions=True)


def _day(ago):
	return add_days(nowdate(), -ago)


def _at(ago, hour=0, minute=0):
	return add_to_date(get_datetime(_day(ago)), hours=hour, minutes=minute)


def _settings_doc():
	return frappe.get_doc("Fleet Settings")


def _posting_ok(company, parts=False):
	"""False when automatic journal entries are on but their accounts belong to another company (so the record would fail)."""
	s = _settings_doc()
	if parts and s.issue_parts_from_stock:
		return False
	if not s.post_journal_entries:
		return True
	for f in ("accrual_account", "fuel_expense_account", "maintenance_expense_account", "custody_account", "cash_account"):
		if not s.get(f) or frappe.db.get_value("Account", s.get(f), "company") != company:
			return False
	return True


def _cost_center(company, branch):
	cc = f"{branch} - {ABBR[company]}"
	return cc if frappe.db.exists("Cost Center", cc) else None


def _customer(name):
	if not frappe.db.exists("Customer", name):
		group = "Commercial" if frappe.db.exists("Customer Group", "Commercial") else frappe.db.get_value("Customer Group", {"is_group": 0}, "name")
		_insert({"doctype": "Customer", "customer_name": name, "customer_type": "Company", "customer_group": group,
			"territory": frappe.db.get_value("Territory", {"is_group": 0}, "name")})
	return name


def _driver_name(key):
	return frappe.db.get_value("Driver", {"license_number": DRIVERS[key][2]}, "name")


def _vehicle(key):
	return VEHICLES[key][2]


def _next_odo(vk, km=0):
	start = _ODO[vk]
	_ODO[vk] = start + km
	return start, start + km


# ------------------------------------------------------------------ masters
def _settings(_x):
	"""Document types and vehicle types when missing, then Fleet Settings only where empty."""
	from ledgerx_fleet import install

	for name, applies_to, mandatory, alert, months in install.DEFAULT_DOCUMENT_TYPES:
		if not frappe.db.exists("Fleet Document Type", name):
			_insert({"doctype": "Fleet Document Type", "type_name": name, "applies_to": applies_to, "mandatory": mandatory, "alert_days": alert, "validity_months": months})
	for name, category, fuel, payload in install.DEFAULT_VEHICLE_TYPES:
		if not frappe.db.exists("Vehicle Type", name):
			_insert({"doctype": "Vehicle Type", "vehicle_type": name, "category": category, "default_fuel_type": fuel, "payload_kg": payload})
	group = "Services" if frappe.db.exists("Item Group", "Services") else "All Item Groups"
	for code, title in (("LX-FLEET-TRIP", "Transport Service"), ("LX-FLEET-RENTAL", "Vehicle Rental")):
		if not frappe.db.exists("Item", code):
			_insert({"doctype": "Item", "item_code": code, "item_name": title, "item_group": group, "stock_uom": "Nos", "is_stock_item": 0, "is_sales_item": 1, "is_purchase_item": 0})
	s = _settings_doc()
	if not s.company and frappe.db.exists("Company", EGYPT):
		frappe.db.set_single_value("Fleet Settings", "company", EGYPT)
	if not s.cost_center and _cost_center(EGYPT, "Cairo"):
		frappe.db.set_single_value("Fleet Settings", "cost_center", "Cairo - LXE")
	if not s.trip_item:
		frappe.db.set_single_value("Fleet Settings", "trip_item", "LX-FLEET-TRIP")
	if not s.rental_item:
		frappe.db.set_single_value("Fleet Settings", "rental_item", "LX-FLEET-RENTAL")
	if not s.driver_incentive_component:
		install.ensure_incentive_component()
	if not s.incentive_per_km:
		frappe.db.set_single_value("Fleet Settings", "incentive_per_km", 0.4)
	frappe.clear_document_cache("Fleet Settings", "Fleet Settings")
	frappe.clear_cache(doctype="Fleet Settings")


def _supplier(name):
	if not frappe.db.exists("Supplier", name):
		group = "Distributor" if frappe.db.exists("Supplier Group", "Distributor") else frappe.db.get_value("Supplier Group", {"is_group": 0}, "name")
		_insert({"doctype": "Supplier", "supplier_name": name, "supplier_group": group, "supplier_type": "Company"})


def _part(row):
	code, title, rate = row
	if not frappe.db.exists("Item", code):
		_insert({"doctype": "Item", "item_code": code, "item_name": title, "item_group": "Demo Goods" if frappe.db.exists("Item Group", "Demo Goods") else "All Item Groups",
			"stock_uom": "Nos", "is_stock_item": 1, "standard_rate": rate, "valuation_rate": rate})


def _plan(name):
	if frappe.db.exists("Service Plan", name):
		return
	vtype, tasks = PLANS[name]
	_insert({"doctype": "Service Plan", "plan_name": name, "vehicle_type": vtype, "is_active": 1,
		"tasks": [{"task": t, "category": c, "interval_km": km, "interval_days": d, "estimated_cost": cost} for t, c, km, d, cost in tasks]})


def _driver(key):
	company, branch, lic, mobile, exp = DRIVERS[key]
	if frappe.db.exists("Driver", {"license_number": lic}):
		return
	taken = set(frappe.get_all("Driver", filters={"employee": ["is", "set"]}, pluck="employee"))
	emps = frappe.get_all("Employee", filters={"company": company, "branch": f"{branch} ({ABBR[company]})", "status": "Active"}, fields=["name", "employee_name"], order_by="name")
	emp = next((e for e in emps if e.name not in taken), None)
	if not emp:
		frappe.throw(f"No free employee in {branch} ({company}). Run ledgerx.demo.foundation first.")
	_insert({"doctype": "Driver", "full_name": emp.employee_name, "employee": emp.name, "status": "Active", "cell_number": mobile, "license_number": lic,
		"issuing_date": _day(1825 - exp), "expiry_date": _day(-exp), "fleet_cost_center": _cost_center(company, branch)})


def _vehicle_doc(key):
	company, branch, plate, make, model, year, vtype, fuel, odo, value, color, plan, tank, payload, owner, _drv, wmi, insurer = VEHICLES[key]
	if frappe.db.exists("Vehicle", plate):
		return
	idx = list(VEHICLES).index(key) + 1
	_insert({"doctype": "Vehicle", "license_plate": plate, "make": make, "model": model, "model_year": year, "vehicle_type": vtype, "fuel_type": fuel,
		"uom": "Litre" if frappe.db.exists("UOM", "Litre") else "Nos", "last_odometer": odo, "vehicle_value": value, "color": color,
		"acquisition_date": _day(730), "location": branch, "company": company, "chassis_no": f"{wmi}{year}XL{idx:08d}", "insurance_company": insurer,
		"policy_no": f"POL-{year}-{idx:05d}", "start_date": _day(200), "end_date": _day(-160), "fleet_cost_center": _cost_center(company, branch),
		"service_plan": plan, "tank_capacity": tank, "payload_kg": payload, "ownership": owner, "fleet_status": "Active"})


def _fleet_docs(key):
	"""Vehicle documents (and the driver's) of one vehicle; a few expiring soon or expired for the alerts."""
	plate = _vehicle(key)
	for dtype, days in STD_DOCS.items():
		days = DOC_EXCEPTIONS.get((key, dtype), days)
		if not frappe.db.exists("Fleet Document", {"applies_to": "Vehicle", "vehicle": plate, "document_type": dtype}):
			_insert({"doctype": "Fleet Document", "applies_to": "Vehicle", "vehicle": plate, "document_type": dtype, "document_no": f"{dtype[:3].upper()}-{plate[-4:]}",
				"issue_date": _day(365 - days), "expiry_date": _day(-days), "issuer": "Traffic Department"})
	dk = VEHICLES[key][15]
	if dk:
		name = _driver_name(dk)
		wanted = [("Driving License", DRIVERS[dk][4], 1825)] + ([DRIVER_EXTRA_DOCS[dk] + (365,)] if dk in DRIVER_EXTRA_DOCS else [])
		for dtype, days, validity in wanted:
			if not name or frappe.db.exists("Fleet Document", {"applies_to": "Driver", "driver": name, "document_type": dtype}):
				continue
			_insert({"doctype": "Fleet Document", "applies_to": "Driver", "driver": name, "document_type": dtype, "document_no": DRIVERS[dk][2],
				"issue_date": _day(validity - days), "expiry_date": _day(-days)})


def _assignment(key):
	dk = VEHICLES[key][15]
	if not dk:
		return
	plate, driver = _vehicle(key), _driver_name(dk)
	if not frappe.db.exists("Fleet Assignment", {"vehicle": plate, "driver": driver}):
		_insert({"doctype": "Fleet Assignment", "vehicle": plate, "driver": driver, "from_date": _day(90), "start_odometer": VEHICLES[key][8] - 3000})


def _gps_device(key):
	dev = f"{ABBR[VEHICLES[key][0]]}-GPS-{key}"
	plate = _vehicle(key)
	if not frappe.db.exists("GPS Device", dev):
		_insert({"doctype": "GPS Device", "device_id": dev, "vehicle": plate, "provider": "Traccar", "status": "Active", "imei": f"35{abs(hash(key)) % 10**13:013d}"})
	if not frappe.db.get_value("Vehicle", plate, "gps_device"):
		frappe.db.set_value("Vehicle", plate, "gps_device", dev, update_modified=False)


def _tire(row):
	serial, brand, size, vk, pos, cost = row
	if frappe.db.exists("Vehicle Tire", serial):
		return
	vals = {"doctype": "Vehicle Tire", "tire_serial": serial, "brand": brand, "size": size, "cost": cost, "purchase_date": _day(200), "expected_life_km": 80000, "tire_type": "All Season"}
	if vk:
		vals.update({"status": "Mounted", "vehicle": _vehicle(vk), "position": pos, "mounted_on": _day(180), "mount_odometer": VEHICLES[vk][8] - 8000})
	else:
		vals["status"] = "In Stock"
	_insert(vals)


# ------------------------------------------------------------------ timeline
def _build_events():
	ev = []
	for t in TRIPS:
		ev.append(_Ev(t[6], 2, "trip", t[0], t))
	for f in FUEL:
		ev.append(_Ev(f[1], 3, "fuel", f[0], f))
	for w in WORK_ORDERS:
		ev.append(_Ev(w[4], 4, "workshop", w[0], w))
	for r in RENTALS:
		ev.append(_Ev(r[2], 1, "rental", r[0], r))
	for e in EXPENSES:
		ev.append(_Ev(e[2], 5, "expense", e[1], e))
	today = getdate(nowdate())
	for vk, v in VEHICLES.items():
		if not v[15]:
			continue
		for d in range(1, 11):
			if getdate(_day(d)) >= get_first_day(today):
				ev.append(_Ev(d, 0, "daylog", vk, (v[15], d, 80 + (list(VEHICLES).index(vk) * 53 + d * 29) % 90)))
	return sorted(ev, key=lambda e: (-e.ago, e.order, e.vk))


def _event(e):
	{"trip": _trip, "fuel": _fuel, "workshop": _workshop, "rental": _rental, "expense": _expense, "daylog": _daylog}[e.kind](e)


def _trip(e):
	vk, dk, ttype, customer, origin, dest, ago, hour, hours, km, basis, rate, kg, cargo, state, exps = e.data
	company = VEHICLES[vk][0]
	if state == "done":
		start_odo, end_odo = _next_odo(vk, km)
	else:
		start_odo, end_odo = _next_odo(vk)[0], None
	plate, driver = _vehicle(vk), _driver_name(dk)
	start = _at(ago, hour)
	if frappe.db.exists("Fleet Trip", {"vehicle": plate, "driver": driver, "origin": origin, "destination": dest, "planned_start": start, "docstatus": ["<", 2]}):
		return
	vals = {"doctype": "Fleet Trip", "trip_type": ttype, "vehicle": plate, "driver": driver, "company": company, "origin": origin, "destination": dest,
		"planned_start": start, "planned_end": add_to_date(start, hours=hours), "cargo_description": cargo, "cargo_weight_kg": kg, "start_odometer": start_odo,
		"billable": 1 if ttype == "Customer Haulage" else 0, "rate_basis": basis, "rate": rate,
		"expenses": [{"expense_type": t, "description": d, "amount": a} for t, d, a in exps]}
	if customer:
		vals["customer"] = _customer(customer)
	if state == "done":
		vals.update({"actual_start": start, "actual_end": add_to_date(start, hours=hours - 1), "end_odometer": end_odo})
	doc = _insert(vals)
	if state == "done":
		doc.submit()
	elif state == "transit":
		from ledgerx_fleet.fleet_management.doctype.fleet_trip.fleet_trip import set_trip_status

		set_trip_status(doc.name, "Dispatched")
		set_trip_status(doc.name, "In Transit")


def _fuel(e):
	vk, ago, litres, rate, step = e.data
	company = VEHICLES[vk][0]
	odo = _next_odo(vk, step)[1]
	plate = _vehicle(vk)
	if frappe.db.exists("Fuel Log", {"vehicle": plate, "odometer": odo, "docstatus": ["<", 2]}):
		return
	doc = _insert({"doctype": "Fuel Log", "posting_date": _day(ago), "vehicle": plate, "driver": _driver_name(VEHICLES[vk][15]) if VEHICLES[vk][15] else None, "odometer": odo,
		"fuel_type": VEHICLES[vk][7], "quantity": litres, "rate": rate, "full_tank": 1, "station_name": "Wataniya Station" if company == EGYPT else "Aramco Station",
		"payment_mode": "Fuel Card", "company": company})
	if _posting_ok(company):
		doc.submit()


def _workshop(e):
	vk, wtype, prio, state, ago, took, problem, tasks, parts, other, supplier = e.data
	company = VEHICLES[vk][0]
	plate = _vehicle(vk)
	odo = _next_odo(vk, 0)[0]
	if frappe.db.exists("Fleet Work Order", {"vehicle": plate, "open_date": _day(ago), "work_type": wtype, "docstatus": ["<", 2]}):
		return
	rates = {c: r for c, _t, r in PARTS}
	vals = {"doctype": "Fleet Work Order", "vehicle": plate, "odometer": odo, "work_type": wtype, "priority": prio, "company": company, "workshop_type": "External",
		"supplier": supplier, "open_date": _day(ago), "start_date": _day(ago), "problem": problem, "other_cost": other, "reported_by": "Fleet supervisor",
		"tasks": [{"description": d, "task_cost": c, "done": 1 if state == "done" else 0} for d, c in tasks],
		"parts": [{"item_code": i, "qty": q, "rate": rates[i]} for i, q in parts]}
	if state == "progress":
		vals["status"] = "In Progress"
		_insert(vals)
		return
	vals["completion_date"] = _day(ago - took)
	doc = _insert(vals)
	if _posting_ok(company, parts=True):
		doc.submit()


def _rental(e):
	vk, customer, ago, length, daily, free, extra, state, km, damage, discount, deposit = e.data
	company = VEHICLES[vk][0]
	plate = _vehicle(vk)
	start, end = _at(ago, 10), _at(ago - length, 10)
	name = frappe.db.get_value("Rental Contract", {"customer": customer, "from_date": start, "docstatus": ["<", 2]}, "name")
	if not name:
		doc = _insert({"doctype": "Rental Contract", "customer": _customer(customer), "company": company, "from_date": start, "to_date": end, "deposit": deposit,
			"terms": "Fuel is the renter's responsibility. Return with the same fuel level. Traffic fines are charged to the renter.",
			"vehicles": [{"vehicle": plate, "rate_per_day": daily, "km_included_per_day": free, "extra_km_rate": extra}]})
		doc.submit()
		name = doc.name
	status = frappe.db.get_value("Rental Contract", name, "status")
	if state in ("active", "returned") and status == "Reserved":
		from ledgerx_fleet.fleet_management.doctype.rental_contract.rental_contract import hand_over

		hand_over(name)
		status = "Active"
	if state == "returned":
		out = frappe.db.get_value("Rental Vehicle", {"parent": name}, "out_odometer") or 0
		_ODO[vk] = max(_ODO[vk], out + km)
		if status == "Active":
			from ledgerx_fleet.fleet_management.doctype.rental_contract.rental_contract import return_vehicles

			row = frappe.db.get_value("Rental Vehicle", {"parent": name}, "name")
			return_vehicles(name, _at(ago - length - 1, 14), {row: out + km}, damage, discount)


def _expense(e):
	dk, vk, ago, cat, amount, paid, litres, status, text, reason = e.data
	company = VEHICLES[vk][0]
	odo = _next_odo(vk, 60)[1] if cat == "Fuel" else None
	driver, plate = _driver_name(dk), _vehicle(vk)
	name = frappe.db.get_value("Driver Expense", {"driver": driver, "vehicle": plate, "expense_date": _day(ago), "category": cat, "amount": amount}, "name")
	if not name:
		name = _insert({"doctype": "Driver Expense", "driver": driver, "vehicle": plate, "expense_date": _day(ago), "category": cat, "amount": amount, "paid_from": paid,
			"litres": litres or None, "odometer": odo, "description": text, "status": "Pending", "company": company}).name
	if status != "Pending" and frappe.db.get_value("Driver Expense", name, "status") == "Pending" and _posting_ok(company):
		doc = frappe.get_doc("Driver Expense", name)
		doc.status, doc.rejection_reason = status, reason or None
		doc.save(ignore_permissions=True)


def _daylog(e):
	dk, d, km = e.data
	vk = e.vk
	start, end = _next_odo(vk, km)
	driver, plate = _driver_name(dk), _vehicle(vk)
	if frappe.db.exists("Driver Odometer Log", {"driver": driver, "log_date": _day(d), "log_type": "Start of Day"}):
		return
	driver_doc = frappe.get_doc("Driver", driver)
	for log_type, odo, hour in (("Start of Day", start, 6), ("End of Day", end, 17)):
		log = _insert({"doctype": "Driver Odometer Log", "driver": driver, "vehicle": plate, "log_date": _day(d), "log_type": log_type, "odometer": odo,
			"logged_at": _at(d, hour, 30), "notes": "Logged from the driver screen"})
		from ledgerx_fleet.utils import hr_link

		hr_link.on_day_event(driver_doc, log_type, log)


def _custody(row):
	dk, ago, etype, amount = row
	company, branch = DRIVERS[dk][0], DRIVERS[dk][1]
	driver = _driver_name(dk)
	if frappe.db.exists("Driver Custody Entry", {"driver": driver, "posting_date": _day(ago), "entry_type": etype, "amount": amount, "docstatus": ["<", 2]}):
		return
	doc = _insert({"doctype": "Driver Custody Entry", "driver": driver, "posting_date": _day(ago), "entry_type": etype, "amount": amount, "company": company,
		"cost_center": _cost_center(company, branch), "reference": f"{MARK} {etype.lower()}"})
	if _posting_ok(company):
		doc.submit()


def _fine(row):
	vk, ago, what, amount, authority, who, status, number = row
	plate = _vehicle(vk)
	if frappe.db.exists("Traffic Fine", {"vehicle": plate, "violation": what, "amount": amount}):
		return
	vals = {"doctype": "Traffic Fine", "vehicle": plate, "fine_datetime": _at(ago, 14), "violation": what, "amount": amount, "authority": authority,
		"responsibility": who, "status": status, "fine_number": number, "due_date": _day(15 - ago), "company": VEHICLES[vk][0]}
	if who == "Driver" and VEHICLES[vk][15]:
		vals["driver"] = _driver_name(VEHICLES[vk][15])
	_insert(vals)


def _incident(row):
	vk, ago, itype, sev, fault, text, claim, claim_no, claimed, deductible, insurer, place = row
	plate = _vehicle(vk)
	if frappe.db.exists("Fleet Incident", {"vehicle": plate, "incident_type": itype, "description": text}):
		return
	vals = {"doctype": "Fleet Incident", "vehicle": plate, "incident_datetime": _at(ago, 11), "incident_type": itype, "severity": sev, "fault": fault, "description": text,
		"location": place, "company": VEHICLES[vk][0], "status": "Claim Filed" if claim else "Under Review", "insurer": insurer}
	if claim:
		vals.update({"claim_status": claim, "claim_no": claim_no, "claimed_amount": claimed, "deductible": deductible, "police_report_no": "PR-2611-" + claim_no[-4:]})
	_insert(vals)


def _invoices(_x):
	"""One draft Sales Invoice from a completed haulage trip and one from the returned rental, with the app's own functions."""
	from ledgerx_fleet.fleet_management.doctype.fleet_trip.fleet_trip import make_sales_invoice as trip_invoice
	from ledgerx_fleet.fleet_management.doctype.rental_contract.rental_contract import make_sales_invoice as rental_invoice

	vk, dk, _t, customer, origin, dest = TRIPS[0][:6]
	trip = frappe.db.get_value("Fleet Trip", {"vehicle": _vehicle(vk), "driver": _driver_name(dk), "origin": origin, "destination": dest, "docstatus": 1}, ["name", "sales_invoice"], as_dict=True)
	if trip and not trip.sales_invoice:
		trip_invoice(trip.name)
	rental = frappe.db.get_value("Rental Contract", {"customer": RENTALS[0][1], "status": "Returned", "docstatus": 1}, ["name", "sales_invoice"], as_dict=True)
	if rental and not rental.sales_invoice:
		rental_invoice(rental.name)


def _service_schedules(key):
	"""Spread the plan schedules over OK / due soon / overdue (only the untouched baseline ones, once)."""
	plate = _vehicle(key)
	final, base = _ODO[key], VEHICLES[key][8]
	rows = frappe.get_all("Service Schedule", filters={"vehicle": plate, "last_service_odometer": base, "last_work_order": ["is", "not set"]}, pluck="name", order_by="name")
	for i, name in enumerate(rows):
		doc = frappe.get_doc("Service Schedule", name)
		km, days = doc.interval_km or 0, doc.interval_days or 0
		share = (1.08, 0.88, 0.4, 0.15)[i % 4]
		doc.last_service_odometer = max(0, int(final - km * share)) if km else final
		doc.last_service_date = _day(int(days * share)) if days else _day(0)
		doc.save(ignore_permissions=True)


def _gps(_x):
	"""Positions through ledgerx_fleet.api.gps.ingest; devices that already have positions are skipped."""
	from ledgerx_fleet.api import gps

	now = now_datetime()
	items = []
	for key in GPS_VEHICLES:
		dev = f"{ABBR[VEHICLES[key][0]]}-GPS-{key}"
		if not frappe.db.exists("GPS Device", dev) or frappe.db.exists("Fleet GPS Position", {"device": dev}):
			continue
		points, speed, parked = ROUTES[key]
		n = len(points)
		for i, (lat, lng) in enumerate(points):
			last = i == n - 1
			v = 0 if parked else speed + (i * 7) % 20
			if key == "E1" and i == 3:
				v = 134  # one speeding event above the 120 km/h limit
			items.append({"device_id": dev, "latitude": lat, "longitude": lng, "speed": v, "heading": 60 + i * 5,
				"timestamp": str(add_to_date(now, minutes=-(n - 1 - i) * 25 - 5)).split(".")[0], "ignition": 0 if (parked and i == n - 1) else 1})
	if not items:
		return
	saved = (gps._check_token, gps._payload)
	gps._check_token, gps._payload = (lambda: None), (lambda: items)
	try:
		gps.ingest()
	finally:
		gps._check_token, gps._payload = saved


def _incentives(_x):
	"""Draft Additional Salary per driver for this month's kilometres (daily end-of-day logs), by the app's own function."""
	from ledgerx_fleet.utils import hr_link

	hr_link.create_incentives(get_first_day(getdate(nowdate())), nowdate())


def _steps():
	_ODO.clear()
	_ODO.update({k: v[8] for k, v in VEHICLES.items()})
	return [
		("Settings, document types, items", _settings, [1]), ("Workshop suppliers", _supplier, SUPPLIERS), ("Spare parts", _part, [_T(r) for r in PARTS]),
		("Service plans", _plan, list(PLANS)), ("Drivers", _driver, list(DRIVERS)), ("Vehicles", _vehicle_doc, list(VEHICLES)),
		("Documents (some expiring or expired)", _fleet_docs, list(VEHICLES)), ("Driver assignments", _assignment, list(VEHICLES)),
		("GPS devices", _gps_device, GPS_VEHICLES), ("Tires", _tire, [_T(r) for r in TIRES]), ("Driver custody (advances)", _custody, [_T(r) for r in CUSTODY]),
		("Timeline: logs, trips, fuel, workshop, rentals, expenses", _event, _build_events()), ("Fines", _fine, [_T(r) for r in FINES]), ("Incidents", _incident, [_T(r) for r in INCIDENTS]),
		("Invoices from a trip and a rental", _invoices, [1]), ("Service schedules", _service_schedules, [k for k in VEHICLES if VEHICLES[k][11]]),
		("GPS positions", _gps, [1]), ("Driver incentives", _incentives, [1]),
	]


def run():
	_say("Fleet demo data")
	failed_any = False
	for label, fn, items in _steps():
		done, failed = run_each(items, fn, f"Demo fleet: {label}")
		failed_any = failed_any or bool(failed)
		_say(f"  {label}: {len(done)} ok, {len(failed)} failed")
	if failed_any:
		_say("Some steps failed. Open Error Log (titles start with 'Demo fleet') and send me the errors.")
	else:
		_say("Done. Open the Fleet workspace: vehicles, expiring documents, trips, maintenance, rentals, expenses, GPS map and incentives are filled.")
