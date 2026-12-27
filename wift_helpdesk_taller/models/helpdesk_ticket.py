from odoo import _, fields, models
from odoo.exceptions import UserError


class HelpdeskTicket(models.Model):
    _inherit = "helpdesk.ticket"

    workshop_visit_id = fields.Many2one(
        "fleet.workshop.visit", string="Mantención", readonly=True, copy=False, index="btree_not_null")
    workshop_visit_state = fields.Selection(related="workshop_visit_id.state", string="Estado de la mantención")

    def write(self, vals):
        res = super().write(vals)
        if "stage_id" in vals and not self.env.context.get("wift_from_visit"):
            for ticket in self.filtered("workshop_visit_id"):
                confirm_stage = ticket.workshop_visit_id.company_id.workshop_confirm_stage_id
                if confirm_stage and ticket.stage_id == confirm_stage:
                    ticket.workshop_visit_id.with_context(wift_from_ticket=True).action_confirm_maintenance()
        return res

    def action_confirm_workshop_maintenance(self):
        """Botón del ticket: confirma la mantención (avisa al cliente) y mueve el ticket a la
        etapa de confirmación si está configurada."""
        for ticket in self:
            visit = ticket.workshop_visit_id
            if not visit:
                raise UserError(_("Este ticket no tiene una mantención asociada."))
            visit.with_context(wift_from_ticket=True).action_confirm_maintenance()
            confirm_stage = visit.company_id.workshop_confirm_stage_id
            if confirm_stage and ticket.stage_id != confirm_stage:
                ticket.with_context(wift_from_visit=True).stage_id = confirm_stage
        return True

    def action_open_workshop_visit(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "fleet.workshop.visit",
            "res_id": self.workshop_visit_id.id,
            "view_mode": "form",
        }
