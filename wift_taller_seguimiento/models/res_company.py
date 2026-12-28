from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    workshop_transfer_project_id = fields.Many2one(
        "project.project", string="Proyecto de traslados",
        help="Proyecto donde se crea una tarea por cada mantención con retiro y devolución.")
    workshop_msg_in_maintenance = fields.Text(
        string="Texto: en mantención", translate=True,
        default="Tu {modelo} patente {patente} ya está en mantención en {taller}. "
                "Te avisaremos cuando tengamos la hora de retiro.")
    workshop_msg_pickup_workshop = fields.Text(
        string="Texto: retiro en taller (operativos y fuera de Santiago)", translate=True,
        default="Tu vehículo patente {patente} estará listo para retirar el {fecha} a las {hora} "
                "en {taller}, {direccion_taller}.")
    workshop_msg_pickup_transfer = fields.Text(
        string="Texto: salida a la dirección de devolución (Estándar, Premium y VIP)", translate=True,
        default="Tu vehículo patente {patente} sale de {taller} el {fecha} a las {hora} "
                "hacia {direccion_devolucion}.")


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    workshop_transfer_project_id = fields.Many2one(
        related="company_id.workshop_transfer_project_id", readonly=False)
    workshop_msg_in_maintenance = fields.Text(related="company_id.workshop_msg_in_maintenance", readonly=False)
    workshop_msg_pickup_workshop = fields.Text(related="company_id.workshop_msg_pickup_workshop", readonly=False)
    workshop_msg_pickup_transfer = fields.Text(related="company_id.workshop_msg_pickup_transfer", readonly=False)
