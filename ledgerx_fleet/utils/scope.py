"""Row-level scope for the Fleet Supervisor: only his drivers, and the vehicles those drivers currently use."""
import frappe

SEE_ALL = {"System Manager", "Fleet Manager", "Fleet Operator", "Accounts User", "Accounts Manager"}
SUPERVISOR = "Fleet Supervisor"
# DocType -> columns that tie a row to a driver and/or a vehicle
SCOPED = {
	"Driver": ("name", None), "Vehicle": (None, "name"),
	"Driver Custody Entry": ("driver", None), "Driver Expense": ("driver", "vehicle"), "Driver Odometer Log": ("driver", "vehicle"),
	"Fleet Assignment": ("driver", "vehicle"), "Fleet Document": ("driver", "vehicle"), "Fleet Incident": ("driver", "vehicle"),
	"Fleet Trip": ("driver", "vehicle"), "Fuel Log": ("driver", "vehicle"), "Traffic Fine": ("driver", "vehicle"),
	"Fleet Work Order": (None, "vehicle"), "Service Schedule": (None, "vehicle"), "Fleet GPS Position": (None, "vehicle"),
	"Vehicle Tire": (None, "vehicle"), "GPS Device": (None, "vehicle"),
}


def _roles(user):
	return set(frappe.get_roles(user))


def sees_all(user=None):
	user = user or frappe.session.user
	return user == "Administrator" or bool(SEE_ALL & _roles(user))


def is_limited_supervisor(user=None):
	user = user or frappe.session.user
	return not sees_all(user) and SUPERVISOR in _roles(user)


def drivers_of(user=None):
	return frappe.get_all("Driver", filters={"fleet_supervisor": user or frappe.session.user}, pluck="name")


def vehicles_of(user=None):
	"""Vehicles used by the supervisor's drivers (the Driver's current vehicle or the Vehicle's current driver)."""
	drivers = drivers_of(user)
	if not drivers:
		return []
	a = frappe.get_all("Driver", filters={"name": ["in", drivers], "current_vehicle": ["is", "set"]}, pluck="current_vehicle")
	b = frappe.get_all("Vehicle", filters={"current_driver": ["in", drivers]}, pluck="name")
	return list(dict.fromkeys(a + b))


def visible_vehicles():
	"""None = no limit, otherwise the vehicle names the current user may see."""
	return vehicles_of() if is_limited_supervisor() else None


def _in(col, doctype, values):
	return "`tab{0}`.`{1}` in ({2})".format(doctype, col, ", ".join(frappe.db.escape(v) for v in values))


def query_conditions(user=None, doctype=None):
	user = user or frappe.session.user
	if not is_limited_supervisor(user):
		return ""
	dcol, vcol = SCOPED[doctype]
	drivers, vehicles = drivers_of(user), vehicles_of(user)
	parts = []
	if dcol and drivers:
		parts.append(_in(dcol, doctype, drivers))
	if vcol and vehicles:
		parts.append(_in(vcol, doctype, vehicles))
	return "(" + " or ".join(parts) + ")" if parts else "1=0"


def has_permission(doc, ptype=None, user=None, **kwargs):
	"""Deny a supervisor a row that is not his drivers' or their vehicles'. Never grants anything.
	Frappe 16 treats None as a denial: True means "no objection", the role permissions still decide."""
	user = user or frappe.session.user
	if not is_limited_supervisor(user):
		return True
	dcol, vcol = SCOPED.get(doc.doctype, (None, None))
	d = doc.name if dcol == "name" else (doc.get(dcol) if dcol else None)
	v = doc.name if vcol == "name" else (doc.get(vcol) if vcol else None)
	if (d and d in drivers_of(user)) or (v and v in vehicles_of(user)):
		return True
	return False


def _cond(doctype):
	def f(user=None):
		return query_conditions(user, doctype)
	f.__name__ = "cond_" + doctype.lower().replace(" ", "_")
	return f


for _dt in SCOPED:
	globals()["cond_" + _dt.lower().replace(" ", "_")] = _cond(_dt)
