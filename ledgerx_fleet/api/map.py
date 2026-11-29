import frappe
from frappe import _
from frappe.utils import add_days, cint, get_datetime, getdate, now_datetime, nowdate

from ledgerx_fleet.utils import logic, scope

MAX_TRACK_POINTS = 400


def _minutes_ago(when):
	return None if not when else max(0, int((now_datetime() - get_datetime(when)).total_seconds() // 60))


@frappe.whitelist()
def board(date=None, vehicle=None):
	"""Live map data: one row per visible vehicle with its last tracker position, driver and status; the day's track for one vehicle.
	A supervisor gets only the vehicles of his own drivers."""
	frappe.has_permission("Vehicle", "read", throw=True)
	day = getdate(date or nowdate())
	allowed = scope.visible_vehicles()
	if vehicle and allowed is not None and vehicle not in allowed:
		frappe.throw(_("This vehicle is not one of your drivers' vehicles"), frappe.PermissionError)
	filters = {"fleet_status": ["not in", ["Sold", "Out of Service"]]}
	if allowed is not None:
		filters["name"] = ["in", allowed or ["-"]]
	rows = frappe.get_all("Vehicle", filters=filters, order_by="name",
		fields=["name", "license_plate", "make", "model", "fleet_status", "current_driver", "last_position_lat", "last_position_lng", "last_position_time"])
	names = [r.name for r in rows]
	drivers = {d.name: d.full_name for d in frappe.get_all("Driver", filters={"name": ["in", [r.current_driver for r in rows if r.current_driver] or ["-"]]}, fields=["name", "full_name"])}
	live = {}
	if names:
		for p in frappe.db.sql("""SELECT p.vehicle, p.speed, p.ignition, p.latitude, p.longitude, p.position_time FROM `tabFleet GPS Position` p
			JOIN (SELECT vehicle, MAX(position_time) t FROM `tabFleet GPS Position` WHERE vehicle IN %s AND position_time < %s GROUP BY vehicle) m
			ON m.vehicle = p.vehicle AND m.t = p.position_time""", (names, add_days(day, 1)), as_dict=True):
			live[p.vehicle] = p
	out = []
	for r in rows:
		p = live.get(r.name)
		if day == getdate(nowdate()) and r.last_position_time and (not p or get_datetime(r.last_position_time) > get_datetime(p.position_time)) \
				and logic.valid_coords(r.last_position_lat, r.last_position_lng):
			pos = {"lat": r.last_position_lat, "lng": r.last_position_lng, "at": str(r.last_position_time), "speed": None, "ignition": None}
		elif p and logic.valid_coords(p.latitude, p.longitude):
			pos = {"lat": p.latitude, "lng": p.longitude, "at": str(p.position_time), "speed": p.speed, "ignition": cint(p.ignition)}
		else:
			pos = None
		mins = _minutes_ago(pos["at"]) if pos else None
		out.append({"name": r.name, "label": r.license_plate or r.name, "model": " ".join(x for x in (r.make, r.model) if x), "status": r.fleet_status,
			"driver": drivers.get(r.current_driver) or r.current_driver, "position": pos, "minutes_ago": mins, "freshness": logic.freshness(mins)})
	track = []
	if vehicle:
		pts = frappe.db.sql("""SELECT latitude, longitude, position_time, speed FROM `tabFleet GPS Position`
			WHERE vehicle=%s AND position_time >= %s AND position_time < %s ORDER BY position_time""", (vehicle, day, add_days(day, 1)), as_dict=True)
		track = [{"lat": p.latitude, "lng": p.longitude, "at": str(p.position_time), "speed": p.speed} for p in logic.thin([p for p in pts if logic.valid_coords(p.latitude, p.longitude)], MAX_TRACK_POINTS)]
	return {"date": str(day), "vehicles": out, "track": track, "scoped": allowed is not None}
