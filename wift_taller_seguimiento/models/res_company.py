from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    workshop_transfer_project_id = fields.Many2one(
        "project.project", string="Proyecto de traslados",
        help="Proyecto donde se crea una tarea por cada mantención con retiro y devolución.")


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    workshop_transfer_project_id = fields.Many2one(
        related="company_id.workshop_transfer_project_id", readonly=False)
