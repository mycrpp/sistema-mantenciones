from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    workshop_whatsapp_template_id = fields.Many2one(
        "whatsapp.template", string="Plantilla de WhatsApp para novedades del taller",
        domain="[('model', '=', 'fleet.workshop.visit.update'), ('status', '=', 'approved')]",
        help="Plantilla aprobada por Meta, creada sobre el modelo 'Actualización de ingreso a taller'.")
    workshop_whatsapp_alert_template_id = fields.Many2one(
        "whatsapp.template", string="Plantilla de WhatsApp para aviso de mantención por km",
        domain="[('model', '=', 'fleet.vehicle'), ('status', '=', 'approved')]",
        help="Plantilla aprobada por Meta, creada sobre el modelo 'Vehículo'. "
             "Variables útiles: Patente, Km para la mantención y Link para agendar.")


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    workshop_whatsapp_template_id = fields.Many2one(
        related="company_id.workshop_whatsapp_template_id", readonly=False)
    workshop_whatsapp_alert_template_id = fields.Many2one(
        related="company_id.workshop_whatsapp_alert_template_id", readonly=False)
