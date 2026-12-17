import base64
from datetime import datetime

import pytz

from odoo import _, fields, http
from odoo.exceptions import AccessError, MissingError
from odoo.http import request

from odoo.addons.portal.controllers.portal import CustomerPortal, pager as portal_pager


# Menú del portal de clientes de Wift. Ajustar las rutas si en /fleet-portal
# las secciones usan otras URLs.
WIFT_PORTAL_SECTIONS = [
    ("inicio", "Inicio", "🏠", "/fleet-portal/home"),
    ("evaluacion", "Evaluación", "⭐", "/fleet-portal/evaluacion"),
    ("flota", "Flota", "🚙", "/fleet-portal/flota"),
    ("taller", "En taller", "🔧", "/my/taller"),
    ("facturas", "Facturas", "🧾", "/fleet-portal/facturas"),
    ("gastos", "Gastos", "💳", "/fleet-portal/gastos"),
    ("casos", "Casos", "📨", "/fleet-portal/casos"),
    ("siniestros", "Siniestros", "🛡️", "/fleet-portal/siniestros"),
    ("dashboard", "Dashboard GPS", "📍", "/fleet-portal/dashboard"),
]


class WorkshopTrackingPortal(CustomerPortal):

    def _wift_show_dashboard(self):
        """El dashboard sólo está activo para algunos clientes."""
        partner = request.env.user.partner_id.commercial_partner_id
        return bool(partner.sudo().portal_dashboard_enabled)

    def _wift_portal_nav_values(self, active="taller"):
        Visit = request.env["fleet.workshop.visit"]
        open_count = (
            Visit.search_count(self._workshop_visit_domain(only_open=True))
            if not request.env.user._is_public() and Visit.has_access("read") else 0)
        sections = [
            {"key": key, "label": label, "icon": icon, "url": url}
            for key, label, icon, url in WIFT_PORTAL_SECTIONS
            if key != "dashboard" or self._wift_show_dashboard()
        ]
        return {
            "wift_sections": sections,
            "wift_active_section": active,
            "wift_taller_count": open_count,
        }

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if "workshop_visit_count" in counters:
            Visit = request.env["fleet.workshop.visit"]
            values["workshop_visit_count"] = (
                Visit.search_count(self._workshop_visit_domain(only_open=True))
                if Visit.has_access("read") else 0)
        return values

    def _workshop_visit_domain(self, only_open=False):
        # Las reglas de registro ya limitan los ingresos al cliente del usuario.
        domain = []
        if only_open:
            domain.append(("state", "not in", ("delivered", "cancelled")))
        return domain

    def _workshop_searchbar_filters(self):
        return {
            "open": {"label": _("En taller"),
                     "domain": [("state", "not in", ("delivered", "cancelled"))]},
            "done": {"label": _("Entregados"), "domain": [("state", "=", "delivered")]},
            "all": {"label": _("Todos"), "domain": []},
        }

    def _workshop_searchbar_sortings(self):
        return {
            "date": {"label": _("Fecha de ingreso"), "order": "date_in desc"},
            "update": {"label": _("Última actualización"), "order": "last_update_date desc"},
            "plate": {"label": _("Patente"), "order": "vehicle_id"},
        }

    @http.route(["/my/taller", "/my/taller/page/<int:page>"],
                type="http", auth="user", website=True)
    def portal_my_workshop_visits(self, page=1, sortby=None, filterby=None, **kw):
        values = self._prepare_portal_layout_values()
        Visit = request.env["fleet.workshop.visit"]

        filters = self._workshop_searchbar_filters()
        sortings = self._workshop_searchbar_sortings()
        filterby = filterby if filterby in filters else "open"
        sortby = sortby if sortby in sortings else "date"
        domain = self._workshop_visit_domain() + filters[filterby]["domain"]

        total = Visit.search_count(domain)
        pager = portal_pager(
            url="/my/taller",
            url_args={"sortby": sortby, "filterby": filterby},
            total=total, page=page, step=self._items_per_page)
        visits = Visit.search(
            domain, order=sortings[sortby]["order"],
            limit=self._items_per_page, offset=pager["offset"])
        # Los clientes del portal no tienen acceso directo a fleet.vehicle ni al
        # taller: la búsqueda se hace con sus permisos y el render en sudo.
        visits = visits.sudo()
        request.session["my_workshop_visits_history"] = visits.ids[:100]

        values.update({
            "visits": visits,
            "page_name": "workshop_visit",
            "default_url": "/my/taller",
            "pager": pager,
            "searchbar_sortings": sortings,
            "sortby": sortby,
            "searchbar_filters": filters,
            "filterby": filterby,
        })
        values.update(self._wift_portal_nav_values())
        return request.render("wift_taller_seguimiento.portal_my_workshop_visits", values)

    @http.route(["/my/taller/<int:visit_id>"], type="http", auth="public", website=True)
    def portal_my_workshop_visit(self, visit_id, access_token=None, **kw):
        try:
            visit_sudo = self._document_check_access(
                "fleet.workshop.visit", visit_id, access_token=access_token)
        except (AccessError, MissingError):
            return request.redirect("/my")

        values = {
            "visit": visit_sudo,
            "updates": visit_sudo.portal_update_ids,
            "steps": visit_sudo._get_portal_steps(),
            "page_name": "workshop_visit",
            "maintenance_submitted": bool(kw.get("solicitud")),
        }
        values.update(self._wift_portal_nav_values())
        values = self._get_page_view_values(
            visit_sudo, access_token, values, "my_workshop_visits_history", False, **kw)
        return request.render("wift_taller_seguimiento.portal_my_workshop_visit", values)

    # Solicitud de mantención --------------------------------------------------
    def _maintenance_vehicles(self):
        """Vehículos del cliente: los que tienen como conductor a su empresa o a un contacto de ella."""
        partner = request.env.user.partner_id.commercial_partner_id
        return request.env["fleet.vehicle"].sudo().search(
            [("driver_id", "child_of", partner.id)], order="license_plate")

    def _maintenance_workshops(self):
        return request.env["res.partner"].sudo().search([("is_workshop", "=", True)], order="name")

    @http.route(["/my/taller/mantencion"], type="http", auth="user", website=True,
                methods=["GET", "POST"])
    def portal_workshop_maintenance_request(self, **post):
        vehicles = self._maintenance_vehicles()
        workshops = self._maintenance_workshops()
        error = {}
        if request.httprequest.method == "POST":
            vehicle = vehicles.filtered(lambda v: str(v.id) == post.get("vehicle_id"))
            workshop = workshops.filtered(lambda w: str(w.id) == post.get("workshop_id"))
            reason = (post.get("reason") or "").strip()
            if not vehicle:
                error["vehicle_id"] = _("Selecciona uno de tus vehículos.")
            if not workshop:
                error["workshop_id"] = _("Selecciona un taller.")
            if not reason:
                error["reason"] = _("Cuéntanos qué mantención necesitas.")
            date_in = False
            if post.get("date_in"):
                # El navegador envía la hora local del cliente (AAAA-MM-DDTHH:MM); Odoo guarda en UTC.
                try:
                    local_dt = datetime.strptime(post["date_in"][:16], "%Y-%m-%dT%H:%M")
                    tz = pytz.timezone(request.env.user.tz or "America/Santiago")
                    date_in = tz.localize(local_dt).astimezone(pytz.utc).replace(tzinfo=None)
                except (ValueError, pytz.UnknownTimeZoneError):
                    error["date_in"] = _("Fecha no válida.")
            try:
                odometer = float((post.get("odometer") or "0").replace(".", "").replace(",", "."))
            except ValueError:
                odometer = 0.0
            if not error:
                user_partner = request.env.user.partner_id
                visit = request.env["fleet.workshop.visit"].sudo().create({
                    "vehicle_id": vehicle.id,
                    "partner_id": vehicle.driver_id.commercial_partner_id.id,
                    "workshop_id": workshop.id,
                    "company_id": vehicle.company_id.id or request.env.company.id,
                    "state": "scheduled",
                    "request_type": "maintenance",
                    "is_portal_request": True,
                    "requested_by_id": user_partner.id,
                    "user_id": vehicle.manager_id.id or False,
                    "date_in": date_in or fields.Datetime.now(),
                    "odometer": odometer,
                    "reason": reason,
                })
                files = [f for f in request.httprequest.files.getlist("attachments") if f and f.filename]
                if files:
                    attachments = request.env["ir.attachment"].sudo().create([{
                        "name": f.filename,
                        "datas": base64.b64encode(f.read()),
                        "res_model": "fleet.workshop.visit",
                        "res_id": visit.id,
                    } for f in files])
                    visit.update_ids[:1].attachment_ids = [(6, 0, attachments.ids)]
                visit._notify_maintenance_request()
                return request.redirect("/my/taller/%s?solicitud=1" % visit.id)

        values = self._prepare_portal_layout_values()
        values.update({
            "page_name": "workshop_maintenance",
            "vehicles": vehicles,
            "workshops": workshops,
            "preselected_plate": (post.get("patente") or "").upper(),
            "post": post,
            "error": error,
        })
        values.update(self._wift_portal_nav_values())
        return request.render("wift_taller_seguimiento.portal_workshop_maintenance_request", values)
