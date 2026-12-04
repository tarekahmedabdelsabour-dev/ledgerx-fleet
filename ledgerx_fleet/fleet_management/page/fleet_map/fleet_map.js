frappe.pages["fleet-map"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Fleet Map"), single_column: true });
	const LEAFLET = "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/";
	const COLORS = { live: "#1a7f4b", recent: "#c98a00", stale: "#7b8794", none: "#7b8794" };
	let map, layer, data = null, picked = null, timer = null;

	const date = page.add_field({ fieldname: "date", label: __("Date"), fieldtype: "Date", default: frappe.datetime.get_today(), change: () => refresh() });
	const veh = page.add_field({ fieldname: "vehicle", label: __("Vehicle"), fieldtype: "Link", options: "Vehicle", change: () => { picked = veh.get_value() || null; refresh(); } });
	page.set_primary_action(__("Refresh"), () => refresh());

	$(wrapper).find(".layout-main-section").html(
		'<div style="display:flex;gap:12px;flex-wrap:wrap">' +
		'<div class="fm-list" style="flex:1 1 280px;max-width:360px;max-height:70vh;overflow:auto"></div>' +
		'<div class="fm-map" style="flex:3 1 420px;height:70vh;min-height:360px;border:1px solid var(--border-color);border-radius:8px"></div></div>'
	);

	function ago(m) {
		if (m === null || m === undefined) return __("No position yet");
		if (m < 1) return __("Just now");
		if (m < 60) return __("{0} min ago", [m]);
		return m < 1440 ? __("{0} h ago", [Math.floor(m / 60)]) : __("{0} d ago", [Math.floor(m / 1440)]);
	}

	function draw() {
		if (!map || !data) return;
		layer.clearLayers();
		const pts = [];
		data.vehicles.forEach((v) => {
			if (picked && v.name !== picked) return;
			if (!v.position) return;
			const moving = v.position.speed && v.position.speed > 3;
			const tip = frappe.utils.escape_html(v.label) + (v.driver ? " - " + frappe.utils.escape_html(v.driver) : "") + " - " + ago(v.minutes_ago) +
				(moving ? " - " + Math.round(v.position.speed) + " " + __("km/h") : "");
			L.circleMarker([v.position.lat, v.position.lng], { radius: 9, color: "#fff", weight: 2, fillColor: COLORS[v.freshness], fillOpacity: 1 })
				.bindTooltip(tip, { permanent: !!picked })
				.on("click", () => { picked = v.name; veh.set_value(v.name); })
				.addTo(layer);
			pts.push([v.position.lat, v.position.lng]);
		});
		if (picked && data.track.length > 1) {
			const line = data.track.map((p) => [p.lat, p.lng]);
			L.polyline(line, { color: "#2563eb", weight: 3, opacity: 0.8 }).addTo(layer);
			line.forEach((p) => pts.push(p));
		}
		if (pts.length) map.fitBounds(pts, { padding: [30, 30], maxZoom: 16 });
	}

	function list() {
		const $l = $(wrapper).find(".fm-list").empty();
		data.vehicles.forEach((v) => {
			const sel = v.name === picked;
			$('<div style="padding:8px 10px;border:1px solid var(--border-color);border-radius:8px;margin-bottom:6px;cursor:pointer;' + (sel ? "background:var(--control-bg);" : "") + '"></div>')
				.html('<span style="display:inline-block;width:10px;height:10px;border-radius:50%;margin-inline-end:6px;background:' + COLORS[v.freshness] + '"></span><b>' + frappe.utils.escape_html(v.label) + "</b>" +
					'<div class="text-muted small">' + (v.driver ? frappe.utils.escape_html(v.driver) + " &middot; " : "") + ago(v.minutes_ago) + "</div>")
				.on("click", () => { picked = sel ? null : v.name; veh.set_value(picked || ""); })
				.appendTo($l);
		});
		if (!data.vehicles.length) $l.html('<div class="text-muted">' + __("No vehicles to show.") + "</div>");
	}

	function refresh() {
		frappe.call({ method: "ledgerx_fleet.api.map.board", args: { date: date.get_value(), vehicle: picked || undefined } }).then((r) => {
			data = r.message;
			list();
			draw();
		});
	}

	function start() {
		if (!(window.L && typeof window.L.map === "function")) {
			$(wrapper).find(".fm-map").html('<div class="text-muted" style="padding:24px">' + __("The map could not be loaded (it needs internet access to cdnjs.cloudflare.com and tile.openstreetmap.org). The list on the side still works.") + "</div>");
			refresh();
			return;
		}
		map = L.map($(wrapper).find(".fm-map")[0]).setView([30.04, 31.23], 6);
		L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: "&copy; OpenStreetMap" }).addTo(map);
		layer = L.layerGroup().addTo(map);
		refresh();
		timer = setInterval(() => { if (!document.hidden && date.get_value() === frappe.datetime.get_today()) refresh(); }, 60000);
	}

	$("<link rel='stylesheet'>").attr("href", LEAFLET + "leaflet.min.css").appendTo("head");
	frappe.require(LEAFLET + "leaflet.min.js", start);
	$(wrapper).on("hide", () => timer && clearInterval(timer));
	$(wrapper).on("show", () => { if (map) { setTimeout(() => map.invalidateSize(), 50); refresh(); } });
};
