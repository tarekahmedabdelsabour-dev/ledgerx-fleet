import frappe
from frappe import _


def validate(doc, method=None):
	sup = doc.get("fleet_supervisor")
	if not sup:
		return
	if doc.get("user") and sup == doc.user:
		frappe.throw(_("A driver cannot supervise himself"))
	if "Fleet Supervisor" not in frappe.get_roles(sup):
		frappe.msgprint(_("Give {0} the Fleet Supervisor role, or he will not see his drivers.").format(sup), indicator="orange")
