import logging

from odoo import fields, models

_logger = logging.getLogger(__name__)


class FleetVehicle(models.Model):
    _inherit = "fleet.vehicle"

    # Variables para la plantilla de WhatsApp del aviso de mantención por km
    whatsapp_phone = fields.Char(string="Teléfono WhatsApp", compute="_compute_whatsapp_alert_values")
    maintenance_request_url = fields.Char(string="Link para agendar", compute="_compute_whatsapp_alert_values")

    def _compute_whatsapp_alert_values(self):
        for vehicle in self:
            phone = self.env.context.get("wift_whatsapp_phone")
            if not phone and vehicle.driver_id:
                _channel, partners = vehicle._get_maintenance_alert_partners()
                phone = partners.filtered("phone")[:1].phone
            vehicle.whatsapp_phone = phone or False
            vehicle.maintenance_request_url = vehicle._maintenance_request_url() if vehicle.license_plate else False

    def _send_maintenance_alert_whatsapp(self, partners):
        template = (self.company_id or self.env.company).workshop_whatsapp_alert_template_id
        if not template:
            _logger.info("Sin plantilla de WhatsApp para el aviso de mantención por km")
            return False
        sent = False
        for partner in partners:
            try:
                composer = self.env["whatsapp.composer"].sudo().with_context(
                    active_model=self._name, active_ids=self.ids, wift_whatsapp_phone=partner.phone,
                ).create({
                    "res_model": self._name,
                    "res_ids": str(self.ids),
                    "wa_template_id": template.id,
                    "batch_mode": False,
                    "phone": partner.phone,
                })
                composer.action_send_whatsapp_template()
                sent = True
            except Exception:
                _logger.exception("No se pudo enviar el aviso de mantención por WhatsApp a %s", partner.display_name)
        return sent
