from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    workshop_whatsapp_template_id = fields.Many2one(
        "whatsapp.template", string="Plantilla de WhatsApp para novedades del taller",
        domain="[('model', '=', 'fleet.workshop.visit.update'), ('status', '=', 'approved')]",
        help="Plantilla aprobada por Meta, creada sobre el modelo 'Actualización de ingreso a taller'.")


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    workshop_whatsapp_template_id = fields.Many2one(
        related="company_id.workshop_whatsapp_template_id", readonly=False)
