import logging

from odoo import fields, models

_logger = logging.getLogger(__name__)


class FleetWorkshopVisitUpdate(models.Model):
    _inherit = "fleet.workshop.visit.update"

    # Campos de ayuda para las variables y el teléfono de la plantilla de WhatsApp
    whatsapp_phone = fields.Char(string="Teléfono WhatsApp", compute="_compute_whatsapp_values")
    license_plate = fields.Char(related="visit_id.license_plate", string="Patente")
    workshop_name = fields.Char(related="visit_id.workshop_id.name", string="Taller")
    portal_url = fields.Char(string="Link de seguimiento", compute="_compute_whatsapp_values")

    def _compute_whatsapp_values(self):
        for update in self:
            phone = self.env.context.get("wift_whatsapp_phone")
            if not phone:
                _channel, partners = update.visit_id._get_customer_notify_settings()
                phone = partners.filtered("phone")[:1].phone
            update.whatsapp_phone = phone or False
            visit = update.visit_id
            update.portal_url = visit.get_base_url() + visit.get_portal_url() if visit else False


class FleetWorkshopVisit(models.Model):
    _inherit = "fleet.workshop.visit"

    def _send_update_whatsapp(self, update, partners):
        template = self.company_id.workshop_whatsapp_template_id
        if not template:
            _logger.info("Sin plantilla de WhatsApp configurada para %s", self.company_id.name)
            return False
        sent = False
        for partner in partners:
            try:
                composer = self.env["whatsapp.composer"].sudo().with_context(
                    active_model=update._name, active_ids=update.ids,
                    wift_whatsapp_phone=partner.phone,
                ).create({
                    "res_model": update._name,
                    "res_ids": str(update.ids),
                    "wa_template_id": template.id,
                    "batch_mode": False,
                    "phone": partner.phone,
                })
                composer.action_send_whatsapp_template()
                sent = True
            except Exception:  # un error de WhatsApp no debe frenar el correo ni el registro
                _logger.exception("No se pudo enviar WhatsApp a %s (%s)", partner.display_name, self.name)
        return sent
