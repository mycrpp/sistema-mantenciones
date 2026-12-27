from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    workshop_helpdesk_team_id = fields.Many2one(
        "helpdesk.team", string="Equipo de Helpdesk para mantenciones",
        help="Cada solicitud de mantención del portal crea un ticket en este equipo.")
    workshop_ticket_type_id = fields.Many2one(
        "helpdesk.ticket.type", string="Tipo de ticket de mantención")
    workshop_confirm_stage_id = fields.Many2one(
        "helpdesk.stage", string="Etapa que confirma la mantención",
        help="Al mover el ticket a esta etapa, la mantención pasa a Confirmado y se avisa al cliente.")


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    workshop_helpdesk_team_id = fields.Many2one(related="company_id.workshop_helpdesk_team_id", readonly=False)
    workshop_ticket_type_id = fields.Many2one(related="company_id.workshop_ticket_type_id", readonly=False)
    workshop_confirm_stage_id = fields.Many2one(related="company_id.workshop_confirm_stage_id", readonly=False)
