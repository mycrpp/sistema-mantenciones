from odoo import fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    is_workshop = fields.Boolean(
        string="Es taller",
        help="Marca este contacto como taller mecánico. Su dirección se mostrará "
             "a los clientes cuando su vehículo esté ingresado allí.",
    )
    workshop_opening_hours = fields.Char(string="Horario de atención")

    portal_dashboard_enabled = fields.Boolean(
        string="Dashboard en portal",
        help="Muestra la sección Dashboard en el menú del portal para este cliente.",
    )

    workshop_notify_channel = fields.Selection(
        [("email", "Correo"), ("whatsapp", "WhatsApp"), ("both", "Correo y WhatsApp"),
         ("none", "No avisar")],
        string="Avisos del taller por", default="email",
        help="Canal por el que este cliente recibe las novedades del taller.")
    workshop_notify_partner_ids = fields.Many2many(
        "res.partner", "res_partner_workshop_notify_rel", "partner_id", "contact_id",
        string="Contactos que reciben los avisos",
        help="Si se deja vacío, se avisa a la empresa y al conductor del vehículo.")
