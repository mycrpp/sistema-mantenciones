import base64
from datetime import datetime

import pytz

from odoo import _, fields, http
from odoo.exceptions import AccessError, MissingError
from odoo.http import request

from odoo.addons.portal.controllers.portal import CustomerPortal, pager as portal_pager

from ..models.plate import normalize_plate


# Menú del portal de clientes de Wift. Ajustar las rutas si en /fleet-portal
# las secciones usan otras URLs.
WIFT_PORTAL_SECTIONS = [
    ("inicio", "Inicio", "🏠", "/fleet-portal/home"),
    ("evaluacion", "Evaluación", "⭐", "/fleet-portal/evaluacion"),
    ("flota", "Flota", "🚙", "/fleet-portal/flota"),
    ("taller", "En taller", "🔧", "/my/taller"),
    ("mantenciones", "Mantenciones", "🛠️", "/my/mantenciones"),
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
        pending_maintenance = (
            Visit.search_count([("request_type", "=", "maintenance"), ("state", "in", ("requested", "scheduled"))])
            if not request.env.user._is_public() and Visit.has_access("read") else 0)
        return {
            "wift_sections": sections,
            "wift_active_section": active,
            "wift_taller_count": open_count,
            "wift_maintenance_count": pending_maintenance,
        }

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if "maintenance_visit_count" in counters:
            Visit = request.env["fleet.workshop.visit"]
            values["maintenance_visit_count"] = (
                Visit.search_count([("request_type", "=", "maintenance")])
                if Visit.has_access("read") else 0)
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

    def _visit_extra_filters(self, kw, with_type=True):
        """Filtros comunes de los listados: patente/modelo, taller y tipo de ingreso."""
        domain = []
        q = (kw.get("q") or "").strip()
        if q:
            # Los usuarios del portal no leen fleet.vehicle: se buscan los vehículos en sudo
            # y el resultado se sigue limitando por las reglas de acceso de los ingresos.
            Vehicle = request.env["fleet.vehicle"].sudo().with_context(active_test=False)
            clean = normalize_plate(q)
            by_plate = Vehicle.search([("license_plate", "!=", False)]).filtered(
                lambda v: clean and clean in normalize_plate(v.license_plate))
            vehicles = by_plate | Vehicle.search([("model_id.name", "ilike", q)])
            domain.append(("vehicle_id", "in", vehicles.ids))
        workshop_id = kw.get("taller")
        if workshop_id and str(workshop_id).isdigit():
            domain.append(("workshop_id", "=", int(workshop_id)))
        tipo = kw.get("tipo")
        if with_type and tipo in ("repair", "maintenance"):
            domain.append(("request_type", "=", tipo))
        return domain, {
            "filter_q": q,
            "filter_taller": int(workshop_id) if workshop_id and str(workshop_id).isdigit() else False,
            "filter_tipo": tipo if with_type and tipo in ("repair", "maintenance") else "",
            "filter_workshops": request.env["res.partner"].sudo().search(
                [("is_workshop", "=", True)], order="name"),
            "filter_with_type": with_type,
        }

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
        if kw.get("auto"):
            # Enlace desde la Flota: /my/taller?auto=HJWR-12 abre el ingreso en curso de ese auto
            current = Visit.search(self._workshop_visit_domain(only_open=True)
                                   + [("license_plate", "=", kw["auto"])], limit=1)
            if current:
                return request.redirect("/my/taller/%s" % current.id)
            kw.setdefault("q", kw["auto"])

        filters = self._workshop_searchbar_filters()
        sortings = self._workshop_searchbar_sortings()
        filterby = filterby if filterby in filters else "open"
        sortby = sortby if sortby in sortings else "date"
        extra_domain, filter_values = self._visit_extra_filters(kw)
        domain = self._workshop_visit_domain() + filters[filterby]["domain"] + extra_domain

        total = Visit.search_count(domain)
        pager = portal_pager(
            url="/my/taller",
            url_args={"sortby": sortby, "filterby": filterby, "q": filter_values["filter_q"],
                      "taller": filter_values["filter_taller"] or "", "tipo": filter_values["filter_tipo"]},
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
            "filter_action": "/my/taller",
        })
        values.update(filter_values)
        values.update(self._wift_portal_nav_values())
        return request.render("wift_taller_seguimiento.portal_my_workshop_visits", values)

    # Sección Mantenciones -----------------------------------------------------
    def _maintenance_searchbar_filters(self):
        return {
            "requested": {"label": _("Solicitadas"), "domain": [("state", "=", "requested")]},
            "pending": {"label": _("Confirmadas"), "domain": [("state", "=", "scheduled")]},
            "progress": {"label": _("En curso"),
                         "domain": [("state", "not in", ("requested", "scheduled", "delivered", "cancelled"))]},
            "done": {"label": _("Terminadas"), "domain": [("state", "=", "delivered")]},
            "cancelled": {"label": _("Canceladas"), "domain": [("state", "=", "cancelled")]},
            "all": {"label": _("Todas"), "domain": []},
        }

    @http.route(["/my/mantenciones", "/my/mantenciones/page/<int:page>"],
                type="http", auth="user", website=True)
    def portal_my_maintenances(self, page=1, sortby=None, filterby=None, **kw):
        values = self._prepare_portal_layout_values()
        Visit = request.env["fleet.workshop.visit"]
        filters = self._maintenance_searchbar_filters()
        sortings = self._workshop_searchbar_sortings()
        filterby = filterby if filterby in filters else "all"
        sortby = sortby if sortby in sortings else "date"
        extra_domain, filter_values = self._visit_extra_filters(kw, with_type=False)
        domain = (self._workshop_visit_domain() + [("request_type", "=", "maintenance")]
                  + filters[filterby]["domain"] + extra_domain)
        total = Visit.search_count(domain)
        pager = portal_pager(
            url="/my/mantenciones",
            url_args={"sortby": sortby, "filterby": filterby, "q": filter_values["filter_q"],
                      "taller": filter_values["filter_taller"] or ""},
            total=total, page=page, step=self._items_per_page)
        visits = Visit.search(domain, order=sortings[sortby]["order"],
                              limit=self._items_per_page, offset=pager["offset"]).sudo()
        request.session["my_workshop_visits_history"] = visits.ids[:100]
        values.update({
            "visits": visits,
            "page_name": "maintenance_list",
            "default_url": "/my/mantenciones",
            "pager": pager,
            "searchbar_sortings": sortings,
            "sortby": sortby,
            "searchbar_filters": filters,
            "filterby": filterby,
            "filter_action": "/my/mantenciones",
            "can_request": bool(self._maintenance_vehicles()),
        })
        values.update(filter_values)
        values.update(self._wift_portal_nav_values(active="mantenciones"))
        return request.render("wift_taller_seguimiento.portal_my_maintenances", values)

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
        values.update(self._wift_portal_nav_values(
            active="mantenciones" if visit_sudo.request_type == "maintenance" else "taller"))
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

    def _maintenance_regions(self):
        return request.env["res.country.state"].sudo().search(
            [("country_id.code", "=", "CL")], order="name")

    @http.route(["/my/mantenciones/nueva", "/my/taller/mantencion"], type="http", auth="user",
                website=True, methods=["GET", "POST"])
    def portal_workshop_maintenance_request(self, **post):
        Visit = request.env["fleet.workshop.visit"].sudo()
        vehicles = self._maintenance_vehicles()
        workshops = self._maintenance_workshops()
        regions = self._maintenance_regions()
        customer = request.env.user.partner_id.commercial_partner_id.sudo()
        min_date = Visit._min_request_date()
        error = {}
        if request.httprequest.method == "POST":
            vehicle = vehicles.filtered(lambda v: str(v.id) == post.get("vehicle_id"))
            workshop = workshops.filtered(lambda w: str(w.id) == post.get("workshop_id"))
            region = regions.filtered(lambda r: str(r.id) == post.get("region_id"))
            city = (post.get("city") or "").strip()
            reason = (post.get("reason") or "").strip()
            if not vehicle:
                error["vehicle_id"] = _("Selecciona uno de tus vehículos.")
            if not workshop:
                error["workshop_id"] = _("Selecciona un taller.")
            if not region:
                error["region_id"] = _("Selecciona la región donde está el vehículo.")
            if not reason:
                error["reason"] = _("Cuéntanos qué mantención necesitas.")
            # Fecha: solo día, desde dos semanas en adelante para alcanzar a coordinar
            date_in = False
            try:
                requested_day = datetime.strptime((post.get("date_in") or "")[:10], "%Y-%m-%d").date()
            except ValueError:
                requested_day = None
            if not requested_day:
                error["date_in"] = _("Elige una fecha en el calendario.")
            elif requested_day < min_date:
                error["date_in"] = _("La fecha debe ser desde el %s, para alcanzar a coordinar.",
                                     min_date.strftime("%d-%m-%Y"))
            else:
                tz = pytz.timezone(request.env.user.tz or "America/Santiago")
                local_dt = datetime.combine(requested_day, datetime.min.time()).replace(hour=9)
                date_in = tz.localize(local_dt).astimezone(pytz.utc).replace(tzinfo=None)
            needs_transfer = Visit._transfer_applies(customer, region, city)
            pickup = (post.get("pickup_address") or "").strip()
            same_return = bool(post.get("same_return"))
            return_address = pickup if same_return else (post.get("return_address") or "").strip()
            if needs_transfer:
                if not pickup:
                    error["pickup_address"] = _("Indica dónde retiramos el vehículo.")
                if not return_address:
                    error["return_address"] = _("Indica dónde lo devolvemos.")
            try:
                odometer = float((post.get("odometer") or "0").replace(".", "").replace(",", "."))
            except ValueError:
                odometer = 0.0
            if not error:
                user_partner = request.env.user.partner_id
                visit = Visit.create({
                    "vehicle_id": vehicle.id,
                    "partner_id": vehicle.driver_id.commercial_partner_id.id,
                    "workshop_id": workshop.id,
                    "company_id": vehicle.company_id.id or request.env.company.id,
                    "state": "requested",
                    "request_type": "maintenance",
                    "is_portal_request": True,
                    "requested_by_id": user_partner.id,
                    "user_id": vehicle.manager_id.id or False,
                    "date_in": date_in,
                    "odometer": odometer,
                    "reason": reason,
                    "service_state_id": region.id,
                    "service_city": city or False,
                    "needs_transfer": needs_transfer,
                    "pickup_address": pickup if needs_transfer else False,
                    "return_address": return_address if needs_transfer else False,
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
                visit._after_portal_request()
                return request.redirect("/my/taller/%s?solicitud=1" % visit.id)

        metropolitana = request.env.ref("base.state_cl_13", raise_if_not_found=False)
        values = self._prepare_portal_layout_values()
        values.update({
            "page_name": "workshop_maintenance",
            "vehicles": vehicles,
            "workshops": workshops,
            "regions": regions,
            "metropolitana_id": metropolitana.id if metropolitana else 0,
            "tier_allows_transfer": customer.fleet_customer_tier in Visit.TRANSFER_TIERS,
            "min_date": min_date.isoformat(),
            "min_date_label": min_date.strftime("%d-%m-%Y"),
            "preselected_plate": normalize_plate(post.get("patente")),
            "post": post,
            "error": error,
        })
        values.update(self._wift_portal_nav_values(active="mantenciones"))
        return request.render("wift_taller_seguimiento.portal_workshop_maintenance_request", values)

    # Ficha del vehículo (desde Flota): contrato, próxima mantención y documentos --------
    def _portal_vehicle(self, vehicle_id):
        partner = request.env.user.partner_id.commercial_partner_id
        return request.env["fleet.vehicle"].sudo().search(
            [("id", "=", vehicle_id), ("driver_id", "child_of", partner.id)], limit=1)

    @http.route(["/my/flota"], type="http", auth="user", website=True)
    def portal_my_fleet(self, patente=None, **kw):
        vehicles = self._maintenance_vehicles()
        if patente:
            clean = normalize_plate(patente)
            match = vehicles.filtered(lambda v: normalize_plate(v.license_plate) == clean)[:1]
            if match:
                return request.redirect("/my/flota/%s" % match.id)
        values = self._prepare_portal_layout_values()
        values.update({"vehicles": vehicles, "page_name": "fleet_list"})
        values.update(self._wift_portal_nav_values(active="flota"))
        return request.render("wift_taller_seguimiento.portal_my_fleet", values)

    @http.route(["/my/flota/<int:vehicle_id>"], type="http", auth="user", website=True)
    def portal_my_vehicle(self, vehicle_id, **kw):
        vehicle = self._portal_vehicle(vehicle_id)
        if not vehicle:
            return request.redirect("/my/flota")
        values = self._prepare_portal_layout_values()
        values.update({
            "vehicle": vehicle,
            "contract": vehicle.portal_contract_id,
            "documents": vehicle.document_ids.filtered("visible_on_portal"),
            "current_visit": vehicle.current_workshop_visit_id,
            "page_name": "fleet_vehicle",
        })
        values.update(self._wift_portal_nav_values(active="flota"))
        return request.render("wift_taller_seguimiento.portal_my_vehicle", values)

    @http.route(["/my/flota/<int:vehicle_id>/documento/<int:document_id>"],
                type="http", auth="user", website=True)
    def portal_vehicle_document(self, vehicle_id, document_id, **kw):
        vehicle = self._portal_vehicle(vehicle_id)
        document = vehicle.document_ids.filtered(
            lambda d: d.id == document_id and d.visible_on_portal) if vehicle else None
        if not document:
            return request.not_found()
        filename = document.file_name or "%s - %s" % (document.name, vehicle.license_plate_display)
        stream = request.env["ir.binary"]._get_stream_from(document, "file", filename=filename)
        return stream.get_response(as_attachment=True)
