"""Aviso de mantención por kilometraje del GPS.

El km actual de cada patente viene de una tarea de Proyecto (una tarea por patente,
alimentada por el GPS). Cuando faltan N km (2.000 por defecto) para el km de la próxima
mantención, se avisa al cliente con un link para agendar en el portal y se crea una
actividad para el encargado del vehículo. El aviso se manda una sola vez por cada km
de mantención.
"""
import logging

from markupsafe import Markup

from odoo import _, api, fields, models

from .plate import format_plate, normalize_plate

_logger = logging.getLogger(__name__)

KM_FIELD_TYPES = ("integer", "float", "char", "monetary")
OPEN_MAINTENANCE_STATES = ("requested", "scheduled", "received", "diagnosis",
                           "waiting_approval", "waiting_parts", "in_repair", "quality_check", "ready")


def _to_km(value):
    """Convierte el valor del campo (número o texto como '45.300 km') a entero."""
    if value in (False, None, ""):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    digits = "".join(ch for ch in str(value).split(",")[0] if ch.isdigit())
    return int(digits) if digits else None


class ResCompany(models.Model):
    _inherit = "res.company"

    workshop_gps_project_id = fields.Many2one(
        "project.project", string="Proyecto GPS por patente",
        help="Proyecto con una tarea por patente donde se guarda el kilometraje que informa el GPS.")
    workshop_gps_km_field_id = fields.Many2one(
        "ir.model.fields", string="Campo km actual (GPS)", ondelete="set null",
        domain="[('model', '=', 'project.task'), ('ttype', 'in', %s)]" % (list(KM_FIELD_TYPES),),
        help="Campo de la tarea con el kilometraje actual del vehículo.")
    workshop_gps_next_km_field_id = fields.Many2one(
        "ir.model.fields", string="Campo km de mantención", ondelete="set null",
        domain="[('model', '=', 'project.task'), ('ttype', 'in', %s)]" % (list(KM_FIELD_TYPES),),
        help="Campo de la tarea con el km dictaminado para la próxima mantención. "
             "Si se deja vacío, se usa 'Próxima mantención (km)' de la ficha del vehículo.")
    workshop_gps_plate_field_id = fields.Many2one(
        "ir.model.fields", string="Campo patente", ondelete="set null",
        domain="[('model', '=', 'project.task'), ('ttype', '=', 'char')]",
        help="Campo de la tarea que tiene la patente. Si se deja vacío, se busca la patente en el título de la tarea.")
    workshop_maintenance_alert_km = fields.Integer(
        string="Avisar cuando falten (km)", default=2000)


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    workshop_gps_project_id = fields.Many2one(related="company_id.workshop_gps_project_id", readonly=False)
    workshop_gps_km_field_id = fields.Many2one(related="company_id.workshop_gps_km_field_id", readonly=False)
    workshop_gps_next_km_field_id = fields.Many2one(related="company_id.workshop_gps_next_km_field_id", readonly=False)
    workshop_gps_plate_field_id = fields.Many2one(related="company_id.workshop_gps_plate_field_id", readonly=False)
    workshop_maintenance_alert_km = fields.Integer(related="company_id.workshop_maintenance_alert_km", readonly=False)


class FleetVehicle(models.Model):
    _inherit = "fleet.vehicle"

    gps_odometer = fields.Integer(string="Km según GPS", readonly=True, copy=False)
    gps_odometer_date = fields.Datetime(string="Última lectura GPS", readonly=True, copy=False)
    gps_task_id = fields.Many2one("project.task", string="Tarea GPS", readonly=True, copy=False)
    km_to_maintenance = fields.Integer(
        string="Km para la mantención", compute="_compute_km_to_maintenance",
        help="Km dictaminado para la próxima mantención menos el km del GPS.")
    maintenance_alert_km_sent = fields.Integer(
        string="Aviso enviado para el km", readonly=True, copy=False,
        help="Km de mantención para el que ya se avisó al cliente (evita avisos repetidos).")
    maintenance_alert_date = fields.Datetime(string="Fecha del aviso", readonly=True, copy=False)

    @api.depends("next_maintenance_km", "gps_odometer", "odometer")
    def _compute_km_to_maintenance(self):
        for vehicle in self:
            current = vehicle.gps_odometer or int(vehicle.odometer or 0)
            vehicle.km_to_maintenance = (vehicle.next_maintenance_km - current) if vehicle.next_maintenance_km else 0

    # Lectura desde Proyecto ----------------------------------------------------
    def _gps_task_values(self, task, company):
        """(km actual, km de mantención) leídos desde la tarea, según los Ajustes."""
        task = task.sudo()
        km = _to_km(task[company.workshop_gps_km_field_id.name]) if company.workshop_gps_km_field_id else None
        next_km = None
        if company.workshop_gps_next_km_field_id:
            next_km = _to_km(task[company.workshop_gps_next_km_field_id.name])
        return km, next_km

    @api.model
    def _gps_task_plate(self, task, company):
        if company.workshop_gps_plate_field_id:
            return normalize_plate(task.sudo()[company.workshop_gps_plate_field_id.name] or "")
        return None

    def _find_gps_task(self, tasks, company):
        """La tarea de esta patente dentro del proyecto GPS."""
        self.ensure_one()
        plate = normalize_plate(self.license_plate)
        if not plate:
            return tasks.browse()
        for task in tasks:
            task_plate = self._gps_task_plate(task, company)
            if task_plate is not None:
                if task_plate == plate:
                    return task
            elif plate in normalize_plate(task.name):
                return task
        return tasks.browse()

    def _sync_gps_from_tasks(self, tasks=None):
        """Copia a cada vehículo el km del GPS y, si viene, el km de mantención de su tarea."""
        by_company = {}
        for vehicle in self:
            company = vehicle.company_id or self.env.company
            by_company.setdefault(company, self.browse())
            by_company[company] |= vehicle
        now = fields.Datetime.now()
        for company, vehicles in by_company.items():
            if not (company.workshop_gps_project_id and company.workshop_gps_km_field_id):
                continue
            company_tasks = (tasks or self.env["project.task"]).sudo()
            if tasks is None:
                company_tasks = company_tasks.search([("project_id", "=", company.workshop_gps_project_id.id)])
            else:
                company_tasks = company_tasks.filtered(
                    lambda t: t.project_id == company.workshop_gps_project_id)
            for vehicle in vehicles:
                task = vehicle._find_gps_task(company_tasks, company)
                if not task:
                    continue
                km, next_km = vehicle._gps_task_values(task, company)
                vals = {"gps_task_id": task.id}
                if km is not None and km != vehicle.gps_odometer:
                    vals.update(gps_odometer=km, gps_odometer_date=now)
                if next_km and next_km != vehicle.next_maintenance_km:
                    vals["next_maintenance_km"] = next_km
                vehicle.sudo().write(vals)

    # Aviso ------------------------------------------------------------------------
    def _needs_maintenance_alert(self):
        self.ensure_one()
        company = self.company_id or self.env.company
        if not (self.next_maintenance_km and self.gps_odometer and self.driver_id):
            return False
        if self.maintenance_alert_km_sent == self.next_maintenance_km:
            return False
        if self.km_to_maintenance > (company.workshop_maintenance_alert_km or 2000):
            return False
        open_visit = self.env["fleet.workshop.visit"].sudo().search_count([
            ("vehicle_id", "=", self.id), ("request_type", "=", "maintenance"),
            ("state", "in", OPEN_MAINTENANCE_STATES)], limit=1)
        return not open_visit

    def _maintenance_request_url(self):
        self.ensure_one()
        return "%s/my/mantenciones/nueva?patente=%s" % (self.get_base_url(), format_plate(self.license_plate))

    def _get_maintenance_alert_partners(self):
        """(canal, contactos) del cliente, con la misma configuración que las novedades del taller."""
        self.ensure_one()
        customer = self.driver_id.commercial_partner_id
        channel = customer.workshop_notify_channel or "email"
        partners = customer.workshop_notify_partner_ids or self.driver_id
        return channel, partners

    def _send_maintenance_alert(self):
        """Avisa al cliente (correo y/o WhatsApp) y al encargado del vehículo (actividad)."""
        for vehicle in self:
            channel, partners = vehicle._get_maintenance_alert_partners()
            remaining = max(vehicle.km_to_maintenance, 0)
            sent = []
            if channel in ("email", "both") and partners.filtered("email"):
                body = self.env["ir.qweb"]._render(
                    "wift_taller_seguimiento.maintenance_km_alert_email", {
                        "vehicle": vehicle.sudo(),
                        "customer": vehicle.driver_id.commercial_partner_id,
                        "remaining": remaining,
                        "fmt_km": lambda n: "{:,.0f}".format(n or 0).replace(",", "."),
                        "request_url": vehicle._maintenance_request_url(),
                    })
                vehicle.message_post(
                    body=body,
                    subject=_("%(plate)s: se acerca tu mantención (faltan %(km)s km)",
                              plate=vehicle.license_plate_display or vehicle.display_name,
                              km="{:,.0f}".format(remaining).replace(",", ".")),
                    partner_ids=partners.filtered("email").ids,
                    message_type="comment",
                    subtype_xmlid="mail.mt_comment",
                    email_layout_xmlid="mail.mail_notification_light",
                )
                sent.append(_("correo"))
            if channel in ("whatsapp", "both"):
                wa_partners = partners.filtered("phone")
                if wa_partners and vehicle._send_maintenance_alert_whatsapp(wa_partners):
                    sent.append("WhatsApp")
            if vehicle.manager_id:
                vehicle.activity_schedule(
                    "mail.mail_activity_data_todo",
                    user_id=vehicle.manager_id.id,
                    summary=_("Agendar mantención: faltan %s km", "{:,.0f}".format(remaining).replace(",", ".")),
                    note=_("El GPS marca %(km)s km y la mantención es a los %(next)s km. "
                           "Se invitó al cliente a agendar desde el portal.",
                           km="{:,.0f}".format(vehicle.gps_odometer).replace(",", "."),
                           next="{:,.0f}".format(vehicle.next_maintenance_km).replace(",", ".")),
                )
            vehicle.message_post(
                body=Markup("<p>%s</p>") % _(
                    "Aviso de mantención por kilometraje (GPS %(km)s km, mantención %(next)s km). Enviado por: %(sent)s.",
                    km=vehicle.gps_odometer, next=vehicle.next_maintenance_km,
                    sent=", ".join(sent) or _("ningún canal (revisa correo o teléfono del cliente)")),
                message_type="comment", subtype_xmlid="mail.mt_note")
            vehicle.sudo().write({
                "maintenance_alert_km_sent": vehicle.next_maintenance_km,
                "maintenance_alert_date": fields.Datetime.now(),
            })

    def _send_maintenance_alert_whatsapp(self, partners):
        """Punto de conexión para WhatsApp (lo implementa wift_taller_whatsapp)."""
        return False

    def _check_maintenance_km_alerts(self):
        to_alert = self.filtered(lambda v: v._needs_maintenance_alert())
        to_alert._send_maintenance_alert()
        return to_alert

    @api.model
    def _cron_maintenance_km_alert(self):
        vehicles = self.search([("next_maintenance_km", ">", 0), ("license_plate", "!=", False)])
        vehicles._sync_gps_from_tasks()
        alerted = vehicles._check_maintenance_km_alerts()
        _logger.info("Aviso de mantención por km: %s vehículos avisados", len(alerted))

    def action_check_maintenance_km(self):
        self._sync_gps_from_tasks()
        self._check_maintenance_km_alerts()
        return True


class ProjectTask(models.Model):
    _inherit = "project.task"

    def write(self, vals):
        res = super().write(vals)
        if self.env.context.get("wift_skip_gps_sync"):
            return res
        for company in self.env.companies | self.company_id:
            fields_watched = {f.name for f in (company.workshop_gps_km_field_id,
                                               company.workshop_gps_next_km_field_id) if f}
            if not company.workshop_gps_project_id or not fields_watched & set(vals):
                continue
            gps_tasks = self.filtered(lambda t: t.project_id == company.workshop_gps_project_id)
            if not gps_tasks:
                continue
            vehicles = self.env["fleet.vehicle"].sudo().search([
                ("license_plate", "!=", False), ("company_id", "in", (company.id, False))])
            # Sólo los vehículos cuya tarea cambió
            vehicles = vehicles.filtered(lambda v: v._find_gps_task(gps_tasks, company))
            vehicles._sync_gps_from_tasks(gps_tasks)
            vehicles._check_maintenance_km_alerts()
        return res
