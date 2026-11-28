def run():
	"""bench --site mysite.localhost execute ledgerx_fleet.demo.run  (the code is in ledgerx_fleet/demo/showcase.py;
	the package already holds the older sample-company loader, so run() is imported lazily to keep `import ledgerx_fleet.demo.data` Frappe-free)."""
	from ledgerx_fleet.demo.showcase import run as _run

	return _run()
