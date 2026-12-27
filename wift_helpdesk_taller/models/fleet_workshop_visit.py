from markupsafe import Markup

from odoo import _, fields, models


class FleetWorkshopVisit(models.Model):
    _inherit = "fleet.workshop.visit"

    helpdesk_ticket_id = fields.Many2one("helpdesk.ticket", string="Ticket", readonly=True, copy=False)

    def _after_portal_request(self):
        res = super()._after_portal_request()
        self._create_helpdesk_ticket()
        return res

    def _create_helpdesk_ticket(self):
        for visit in self.filtered(lambda v: not v.helpdesk_ticket_id):
            company = visit.company_id
            if not company.workshop_helpdesk_team_id:
                continue
            plate = visit.license_plate or visit.vehicle_id.display_name
            date = fields.Datetime.context_timestamp(visit, visit.date_in).strftime("%d-%m-%Y") if visit.date_in else "-"
            transfer = (Markup("<li><b>%s</b> %s</li><li><b>%s</b> %s</li>") % (
                _("Retiro en:"), visit.pickup_address or "-", _("Devolución en:"), visit.return_address or "-")
                if visit.needs_transfer else Markup("<li>%s</li>") % _("Sin traslado: el cliente lleva el vehículo."))
            description = Markup(
                "<p>%s <b>%s</b></p><ul><li><b>%s</b> %s</li><li><b>%s</b> %s</li><li><b>%s</b> %s</li>"
                "<li><b>%s</b> %s, %s</li>%s</ul><p>%s</p><p>%s</p>"
            ) % (
                _("Solicitud de mantención desde el portal:"), visit.name,
                _("Vehículo:"), "%s (%s)" % (plate, visit.vehicle_id.model_id.display_name or ""),
                _("Taller:"), visit.workshop_id.name or "-",
                _("Fecha solicitada:"), date,
                _("Lugar:"), visit.service_city or "-", visit.service_state_id.name or "-",
                transfer, visit.reason or "",
                _("Para confirmar, usa el botón «Confirmar mantención» o mueve el ticket a la etapa de confirmación."),
            )
            ticket = self.env["helpdesk.ticket"].sudo().create({
                "name": _("Mantención %(plate)s · %(ref)s", plate=plate, ref=visit.name),
                "team_id": company.workshop_helpdesk_team_id.id,
                "ticket_type_id": company.workshop_ticket_type_id.id or False,
                "partner_id": (visit.requested_by_id or visit.partner_id).id,
                "description": description,
                "workshop_visit_id": visit.id,
            })
            visit.helpdesk_ticket_id = ticket

    def action_confirm_maintenance(self):
        res = super().action_confirm_maintenance()
        if not self.env.context.get("wift_from_ticket"):
            # Confirmada desde el ingreso: el ticket también pasa a la etapa de confirmación
            for visit in self.filtered("helpdesk_ticket_id"):
                stage = visit.company_id.workshop_confirm_stage_id
                if stage and visit.helpdesk_ticket_id.stage_id != stage:
                    visit.helpdesk_ticket_id.sudo().with_context(wift_from_visit=True).stage_id = stage
        return res
