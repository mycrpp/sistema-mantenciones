from urllib.parse import quote_plus

from datetime import timedelta

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .plate import format_plate, normalize_plate

# Orden del flujo de reparación. El porcentaje se usa en la barra de progreso del portal.
WORKSHOP_STATES = [
    ("requested", "Solicitado"),
    ("scheduled", "Confirmado"),
    ("received", "Recibido en taller"),
    ("diagnosis", "En diagnóstico"),
    ("waiting_approval", "Esperando aprobación"),
    ("waiting_parts", "Esperando repuestos"),
    ("in_repair", "En reparación"),
    ("quality_check", "Control de calidad"),
    ("ready", "Listo para retiro"),
    ("delivered", "Entregado"),
    ("cancelled", "Cancelado"),
]
STATE_PROGRESS = {
    "requested": 0,
    "scheduled": 0,
    "received": 10,
    "diagnosis": 25,
    "waiting_approval": 35,
    "waiting_parts": 45,
    "in_repair": 60,
    "quality_check": 80,
    "ready": 95,
    "delivered": 100,
    "cancelled": 0,
}
# Pasos que se muestran en la línea de tiempo del portal (los estados de espera
# se muestran como avisos y no como pasos).
PORTAL_STEPS = ["received", "diagnosis", "in_repair", "quality_check", "ready", "delivered"]


class FleetWorkshopVisit(models.Model):
    _name = "fleet.workshop.visit"
    _description = "Ingreso de vehículo a taller"
    _inherit = ["portal.mixin", "mail.thread", "mail.activity.mixin"]
    _order = "date_in desc, id desc"
    _check_company_auto = True

    name = fields.Char(
        string="Referencia", required=True, copy=False, readonly=True,
        default=lambda self: _("Nuevo"))
    company_id = fields.Many2one(
        "res.company", string="Compañía", required=True,
        default=lambda self: self.env.company)
    vehicle_id = fields.Many2one(
        "fleet.vehicle", string="Vehículo", required=True, tracking=True,
        check_company=True, index=True)
    license_plate = fields.Char(
        string="Patente", compute="_compute_license_plate", search="_search_license_plate",
        help="Patente del vehículo con guion antes de los números (ej: HJWR-12).")
    vehicle_model_id = fields.Many2one(related="vehicle_id.model_id", string="Modelo")
    partner_id = fields.Many2one(
        "res.partner", string="Cliente", required=True, tracking=True, index=True,
        compute="_compute_partner_id", store=True, readonly=False, precompute=True,
        help="Cliente que podrá ver este ingreso en el portal (incluidos sus contactos).")
    workshop_id = fields.Many2one(
        "res.partner", string="Taller", required=True, tracking=True,
        domain=[("is_workshop", "=", True)])
    workshop_address = fields.Char(
        string="Dirección del taller", compute="_compute_workshop_address")
    workshop_phone = fields.Char(related="workshop_id.phone", string="Teléfono del taller")
    workshop_maps_url = fields.Char(compute="_compute_workshop_address")
    workshop_maps_embed_url = fields.Char(compute="_compute_workshop_address")
    state = fields.Selection(
        WORKSHOP_STATES, string="Estado", required=True, default="received",
        tracking=True, index=True)
    progress = fields.Integer(string="Avance (%)", compute="_compute_progress")
    date_in = fields.Datetime(
        string="Fecha de ingreso", required=True, default=fields.Datetime.now, tracking=True)
    date_estimated = fields.Datetime(string="Entrega estimada", tracking=True)
    date_out = fields.Datetime(string="Fecha de entrega", tracking=True, copy=False)
    pickup_datetime = fields.Datetime(
        string="Hora de retiro", tracking=True, copy=False,
        help="Hora en que el vehículo está listo para salir del taller. Al guardarla se avisa al cliente: "
             "si no tiene traslado (operativo o fuera de Santiago), que lo retire en el taller; "
             "si tiene traslado, que a esa hora sale hacia su dirección de devolución.")
    odometer = fields.Float(string="Kilometraje al ingreso")
    reason = fields.Text(string="Motivo del ingreso")
    user_id = fields.Many2one(
        "res.users", string="Responsable", default=lambda self: self.env.user, tracking=True)
    update_ids = fields.One2many(
        "fleet.workshop.visit.update", "visit_id", string="Actualizaciones")
    portal_update_ids = fields.One2many(
        "fleet.workshop.visit.update", "visit_id",
        domain=[("visible_on_portal", "=", True)], string="Actualizaciones visibles")
    last_update_date = fields.Datetime(
        string="Última actualización", compute="_compute_last_update", store=True)
    # Lugar del servicio y traslado (solicitudes desde el portal)
    service_state_id = fields.Many2one(
        "res.country.state", string="Región", domain="[('country_id.code', '=', 'CL')]")
    service_city = fields.Char(string="Ciudad")
    needs_transfer = fields.Boolean(
        string="Con traslado", readonly=True, copy=False,
        help="Wift retira y devuelve el vehículo (cliente Estándar, Premium o VIP en Santiago).")
    pickup_address = fields.Char(string="Dirección de retiro")
    return_address = fields.Char(string="Dirección de devolución")
    transfer_task_id = fields.Many2one("project.task", string="Tarea de traslado", readonly=True, copy=False)
    request_type = fields.Selection(
        [("repair", "Reparación"), ("maintenance", "Mantención")],
        string="Tipo de ingreso", default="repair", required=True, tracking=True)
    requested_by_id = fields.Many2one(
        "res.partner", string="Solicitado por", readonly=True, copy=False,
        help="Contacto del cliente que pidió la mantención desde el portal.")
    is_portal_request = fields.Boolean(string="Solicitado desde el portal", readonly=True, copy=False)

    @api.depends("vehicle_id.license_plate")
    def _compute_license_plate(self):
        for visit in self:
            visit.license_plate = format_plate(visit.vehicle_id.license_plate)

    def _search_license_plate(self, operator, value):
        """Busca con o sin guion: 'HJWR-12', 'hjwr12' y 'HJWR' encuentran el mismo auto."""
        # Odoo 19 convierte "=" en "in" con una lista de valores.
        if operator == "in" and not isinstance(value, str) and all(isinstance(v, str) for v in value):
            exact = {normalize_plate(v) for v in value}
            partial = None
        elif operator in ("ilike", "like", "=ilike", "=") and isinstance(value, str):
            exact = {normalize_plate(value)} if operator in ("=", "=ilike") else None
            partial = normalize_plate(value) if exact is None else None
        else:
            return [("vehicle_id.license_plate", operator, value)]
        vehicles = self.env["fleet.vehicle"].sudo().with_context(active_test=False).search_fetch(
            [("license_plate", "!=", False)], ["license_plate"])
        if exact is not None:
            ids = vehicles.filtered(lambda v: normalize_plate(v.license_plate) in exact).ids
        else:
            ids = vehicles.filtered(lambda v: partial in normalize_plate(v.license_plate)).ids
        return [("vehicle_id", "in", ids)]

    @api.depends("vehicle_id")
    def _compute_partner_id(self):
        for visit in self:
            if visit.vehicle_id and not visit.partner_id:
                driver = visit.vehicle_id.driver_id
                visit.partner_id = driver.commercial_partner_id if driver else False

    @api.depends(
        "workshop_id.street", "workshop_id.street2", "workshop_id.city",
        "workshop_id.state_id", "workshop_id.country_id")
    def _compute_workshop_address(self):
        for visit in self:
            w = visit.workshop_id
            parts = [w.street, w.street2, w.city, w.state_id.name, w.country_id.name]
            address = ", ".join(p for p in parts if p)
            visit.workshop_address = address
            query = quote_plus(address or w.name or "")
            visit.workshop_maps_url = (
                "https://www.google.com/maps/search/?api=1&query=%s" % query if query else False)
            visit.workshop_maps_embed_url = (
                "https://maps.google.com/maps?q=%s&output=embed" % query if query else False)

    @api.depends("state")
    def _compute_progress(self):
        for visit in self:
            visit.progress = STATE_PROGRESS.get(visit.state, 0)

    @api.depends("update_ids.date")
    def _compute_last_update(self):
        for visit in self:
            visit.last_update_date = max(visit.update_ids.mapped("date"), default=False)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("Nuevo")) == _("Nuevo"):
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    "fleet.workshop.visit") or _("Nuevo")
        visits = super().create(vals_list)
        for visit in visits:
            visit._add_state_update()
            visit._subscribe_customer()
            if visit.pickup_datetime:
                visit._add_pickup_update()
        return visits

    def write(self, vals):
        if vals.get("state") == "delivered" and "date_out" not in vals:
            vals["date_out"] = fields.Datetime.now()
        res = super().write(vals)
        if "state" in vals:
            for visit in self:
                visit._add_state_update()
        if vals.get("pickup_datetime"):
            for visit in self:
                visit._add_pickup_update()
        if "partner_id" in vals:
            self._subscribe_customer()
        return res

    def _subscribe_customer(self):
        # El cliente sigue el ingreso para recibir las respuestas a sus mensajes. Las novedades
        # del taller le llegan por _notify_customer_update según el canal que eligió.
        comment = self.env.ref("mail.mt_comment")
        for visit in self.filtered("partner_id"):
            visit.message_subscribe(partner_ids=visit.partner_id.ids, subtype_ids=comment.ids)

    # Avisos al cliente ----------------------------------------------------------
    def _get_customer_notify_settings(self):
        """(canal, contactos) según la ficha del cliente."""
        self.ensure_one()
        customer = self.partner_id.commercial_partner_id
        channel = customer.workshop_notify_channel or "email"
        partners = customer.workshop_notify_partner_ids
        if not partners:
            partners = self.partner_id | self.vehicle_id.driver_id
        return channel, partners

    def _notify_customer_update(self, update):
        """Envía una novedad del taller al cliente por correo, WhatsApp o ambos."""
        self.ensure_one()
        channel, partners = self._get_customer_notify_settings()
        sent = []
        if channel in ("email", "both"):
            email_partners = partners.filtered("email")
            if email_partners:
                self._send_update_email(update, email_partners)
                sent.append("Correo")
        if channel in ("whatsapp", "both"):
            wa_partners = partners.filtered("phone")
            if wa_partners and self._send_update_whatsapp(update, wa_partners):
                sent.append("WhatsApp")
        update.sudo().notified_channels = ", ".join(sent) or False
        return sent

    def _update_email_subject(self, update):
        plate = self.license_plate or self.vehicle_id.display_name
        if update.is_state_change:
            return _("%(plate)s: %(state)s", plate=plate, state=update.title)
        return _("%(plate)s: %(title)s", plate=plate, title=update.title)

    def _send_update_email(self, update, partners):
        body = self.env["ir.qweb"]._render(
            "wift_taller_seguimiento.workshop_update_email", {
                "visit": self.sudo(),
                "update": update.sudo(),
                "portal_url": self.get_base_url() + self.get_portal_url(),
            })
        self.message_post(
            body=body,
            subject=self._update_email_subject(update),
            partner_ids=partners.ids,
            message_type="comment",
            subtype_xmlid="wift_taller_seguimiento.mt_workshop_update",
            attachment_ids=update.attachment_ids.ids,
            email_layout_xmlid="mail.mail_notification_light",
        )

    def _send_update_whatsapp(self, update, partners):
        """Punto de conexión para WhatsApp. Lo implementa el módulo del canal elegido
        (WhatsApp de Odoo Enterprise o un proveedor). Devuelve True si se envió."""
        return False

    def _add_state_update(self):
        """Registra automáticamente una actualización visible cuando cambia el estado."""
        self.ensure_one()
        label = dict(self._fields["state"].selection).get(self.state)
        description = False
        if self.request_type == "maintenance" and self.state == "in_repair":
            label = _("En mantención")
            description = self._format_customer_text(self.company_id.workshop_msg_in_maintenance)
        self.env["fleet.workshop.visit.update"].create({
            "visit_id": self.id,
            "title": label,
            "description": description,
            "state": self.state,
            "is_state_change": True,
        })

    # Textos de los avisos (editables en Ajustes → Taller) ------------------------
    def _customer_text_values(self):
        self.ensure_one()
        local = lambda dt: fields.Datetime.context_timestamp(
            self.with_context(tz=self.partner_id.tz or self.env.user.tz or "America/Santiago"), dt) if dt else None
        pickup = local(self.pickup_datetime)
        return {
            "patente": self.license_plate or "",
            "modelo": self.vehicle_id.model_id.display_name or "",
            "cliente": self.partner_id.name or "",
            "taller": self.workshop_id.name or "",
            "direccion_taller": self.workshop_address or "",
            "direccion_devolucion": self.return_address or "",
            "fecha": pickup.strftime("%d-%m-%Y") if pickup else "",
            "hora": pickup.strftime("%H:%M") if pickup else "",
        }

    def _format_customer_text(self, template):
        """Reemplaza {patente}, {hora}, {fecha}, {taller}, etc. Un marcador desconocido queda tal cual."""
        if not template:
            return False
        values = self._customer_text_values()

        class _Keep(dict):
            def __missing__(self, key):
                return "{%s}" % key
        try:
            return template.format_map(_Keep(values))
        except (ValueError, IndexError):
            return template

    def _add_pickup_update(self):
        """Aviso de la hora de retiro: en taller (sin traslado) o despacho a la dirección de devolución."""
        self.ensure_one()
        company = self.company_id
        if self.needs_transfer:
            title = _("Hora de salida hacia tu dirección")
            template = company.workshop_msg_pickup_transfer
        else:
            title = _("Hora de retiro en el taller")
            template = company.workshop_msg_pickup_workshop
        self.env["fleet.workshop.visit.update"].create({
            "visit_id": self.id,
            "title": title,
            "description": self._format_customer_text(template),
            "state": self.state,
        })

    # Reglas de la solicitud ----------------------------------------------------
    MIN_NOTICE_DAYS = 14
    TRANSFER_TIERS = ("estandar", "premium", "vip")

    @api.model
    def _min_request_date(self):
        """Primera fecha que el cliente puede pedir: dos semanas desde hoy, para coordinar."""
        return fields.Date.context_today(self) + timedelta(days=self.MIN_NOTICE_DAYS)

    @api.model
    def _transfer_applies(self, customer, region, city):
        """Hay traslado solo para clientes Estándar, Premium o VIP en Santiago (Región Metropolitana).
        Los clientes Operativos o de otras regiones llevan el vehículo al taller."""
        metropolitana = self.env.ref("base.state_cl_13", raise_if_not_found=False)
        return bool(
            customer.commercial_partner_id.fleet_customer_tier in self.TRANSFER_TIERS
            and metropolitana and region == metropolitana
            and (city or "").strip().lower() == "santiago")

    def _get_transfer_project(self):
        self.ensure_one()
        project = self.company_id.workshop_transfer_project_id
        if not project:
            Project = self.env["project.project"].sudo()
            project = Project.search([("name", "=ilike", "traslados")], limit=1) or Project.create(
                {"name": "Traslados", "company_id": self.company_id.id})
        return project

    def _create_transfer_task(self):
        for visit in self.filtered(lambda v: v.needs_transfer and not v.transfer_task_id):
            project = visit._get_transfer_project()
            plate = visit.license_plate or visit.vehicle_id.display_name
            description = Markup(
                "<p><b>%s</b> %s</p><ul><li><b>%s</b> %s</li><li><b>%s</b> %s</li>"
                "<li><b>%s</b> %s</li><li><b>%s</b> %s</li><li><b>%s</b> %s</li></ul>"
            ) % (
                _("Traslado para mantención"), visit.name,
                _("Vehículo:"), "%s (%s)" % (plate, visit.vehicle_id.model_id.display_name or ""),
                _("Cliente:"), visit.partner_id.display_name or "-",
                _("Retiro en:"), visit.pickup_address or "-",
                _("Devolución en:"), visit.return_address or "-",
                _("Taller:"), "%s, %s" % (visit.workshop_id.name, visit.workshop_address or ""),
            )
            visit.transfer_task_id = self.env["project.task"].sudo().create({
                "name": _("Traslado %(plate)s · %(ref)s", plate=plate, ref=visit.name),
                "project_id": project.id,
                "partner_id": visit.partner_id.id,
                "date_deadline": visit.date_in,
                "description": description,
            })

    def _after_portal_request(self):
        """Se llama después de crear una solicitud desde el portal."""
        self._create_transfer_task()
        self._notify_maintenance_request()

    def action_confirm_maintenance(self):
        """El encargado confirma la mantención: pasa de Solicitado a Confirmado y avisa al cliente."""
        to_confirm = self.filtered(lambda v: v.state == "requested")
        if to_confirm:
            to_confirm.write({"state": "scheduled"})
        return True

    # Solicitudes de mantención desde el portal ---------------------------------
    def _get_maintenance_notify_partners(self):
        """Quién recibe el aviso de una mantención pedida en el portal: el taller
        y el encargado del vehículo (responsable de flota y responsable del ingreso)."""
        self.ensure_one()
        partners = self.workshop_id | self.vehicle_id.manager_id.partner_id | self.user_id.partner_id
        return partners.filtered("email") - self.requested_by_id

    def _notify_maintenance_request(self):
        for visit in self:
            partners = visit._get_maintenance_notify_partners()
            if partners:
                visit.message_subscribe(partner_ids=partners.ids)
            fmt = lambda dt: fields.Datetime.context_timestamp(visit, dt).strftime("%d-%m-%Y") if dt else "-"
            km = ("{:,.0f}".format(visit.odometer).replace(",", ".") + " km") if visit.odometer else "-"
            body = Markup(
                "<p><b>%s</b></p><ul>"
                "<li>%s %s</li><li>%s %s</li><li>%s %s</li><li>%s %s</li><li>%s %s</li><li>%s %s</li>"
                "</ul><p>%s</p>"
            ) % (
                _("Nueva solicitud de mantención desde el portal"),
                _("Vehículo:"), "%s (%s)" % (visit.license_plate or "-", visit.vehicle_id.model_id.display_name or ""),
                _("Cliente:"), visit.partner_id.display_name or "-",
                _("Solicitado por:"), visit.requested_by_id.display_name or "-",
                _("Taller:"), visit.workshop_id.display_name or "-",
                _("Fecha solicitada:"), fmt(visit.date_in),
                _("Kilometraje:"), km,
                visit.reason or "",
            )
            if visit.needs_transfer:
                body += Markup("<p><b>%s</b> %s<br/><b>%s</b> %s</p>") % (
                    _("Retiro en:"), visit.pickup_address or "-",
                    _("Devolución en:"), visit.return_address or "-")
            else:
                body += Markup("<p>%s</p>") % _("Sin traslado: el cliente lleva el vehículo al taller.")
            visit.message_post(
                body=body,
                subject=_("Mantención solicitada: %(plate)s (%(ref)s)",
                          plate=visit.license_plate or visit.vehicle_id.display_name, ref=visit.name),
                partner_ids=partners.ids,
                message_type="comment",
                subtype_xmlid="mail.mt_note",
                attachment_ids=visit.update_ids.attachment_ids.ids,
            )
            responsible = visit.user_id or visit.vehicle_id.manager_id
            if responsible:
                visit.activity_schedule(
                    "mail.mail_activity_data_todo",
                    user_id=responsible.id,
                    summary=_("Confirmar mantención con el taller"),
                    note=_("Solicitud enviada por %s desde el portal.", visit.requested_by_id.display_name or "-"),
                )

    # Botones de estado -------------------------------------------------------
    def _set_state(self, state):
        if self.filtered(lambda v: v.state in ("delivered", "cancelled")) and state != "received":
            raise UserError(_("No se puede cambiar el estado de un ingreso cerrado."))
        self.write({"state": state})

    def action_received(self):
        self.write({"state": "received"})

    def action_diagnosis(self):
        self._set_state("diagnosis")

    def action_waiting_approval(self):
        self._set_state("waiting_approval")

    def action_waiting_parts(self):
        self._set_state("waiting_parts")

    def action_in_repair(self):
        self._set_state("in_repair")

    def action_quality_check(self):
        self._set_state("quality_check")

    def action_ready(self):
        self._set_state("ready")

    def action_delivered(self):
        self._set_state("delivered")

    def action_cancel(self):
        self._set_state("cancelled")

    # Portal ------------------------------------------------------------------
    def _compute_access_url(self):
        super()._compute_access_url()
        for visit in self:
            visit.access_url = "/my/taller/%s" % visit.id

    def _get_portal_steps(self):
        """Pasos para la línea de tiempo: [(clave, etiqueta, 'done'|'current'|'todo')]."""
        self.ensure_one()
        labels = dict(WORKSHOP_STATES)
        current_progress = STATE_PROGRESS.get(self.state, 0)
        steps = []
        for key in PORTAL_STEPS:
            step_progress = STATE_PROGRESS[key]
            if self.state == key:
                status = "current"
            elif step_progress < current_progress:
                status = "done"
            else:
                status = "todo"
            steps.append((key, labels[key], status))
        return steps

    def _get_report_base_filename(self):
        self.ensure_one()
        return "Ingreso a taller - %s" % self.name

    def action_preview_visit(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_url",
            "target": "self",
            "url": self.get_portal_url(),
        }
