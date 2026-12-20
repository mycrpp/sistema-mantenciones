from odoo import api, fields, models

from .plate import format_plate


class FleetVehicle(models.Model):
    _inherit = "fleet.vehicle"

    license_plate_display = fields.Char(
        string="Patente", compute="_compute_license_plate_display",
        help="Patente con guion antes de los números (ej: HJWR-12).")
    # Contrato y próxima mantención (se muestran al cliente en el portal)
    contracted_km = fields.Integer(string="Km contratados", help="Kilometraje total incluido en el contrato.")
    next_maintenance_date = fields.Date(string="Próxima mantención (fecha)")
    next_maintenance_km = fields.Integer(string="Próxima mantención (km)")
    document_ids = fields.One2many("fleet.vehicle.document", "vehicle_id", string="Documentos")
    portal_contract_id = fields.Many2one(
        "fleet.vehicle.log.contract", compute="_compute_portal_contract", string="Contrato vigente")
    km_remaining = fields.Integer(string="Km disponibles", compute="_compute_portal_contract")
    workshop_visit_ids = fields.One2many(
        "fleet.workshop.visit", "vehicle_id", string="Ingresos a taller")
    workshop_visit_count = fields.Integer(compute="_compute_workshop_visit_count")
    current_workshop_visit_id = fields.Many2one(
        "fleet.workshop.visit", compute="_compute_workshop_visit_count",
        string="Ingreso a taller en curso")

    @api.depends("log_contracts.state", "log_contracts.start_date", "contracted_km", "odometer")
    def _compute_portal_contract(self):
        for vehicle in self:
            contracts = vehicle.log_contracts.filtered(lambda c: c.state in ("open", "expired", "futur"))
            contracts = contracts.sorted(lambda c: (c.state == "open", c.start_date or fields.Date.today()), reverse=True)
            vehicle.portal_contract_id = contracts[:1]
            vehicle.km_remaining = max(vehicle.contracted_km - int(vehicle.odometer or 0), 0) if vehicle.contracted_km else 0

    @api.depends("license_plate")
    def _compute_license_plate_display(self):
        for vehicle in self:
            vehicle.license_plate_display = format_plate(vehicle.license_plate)

    @api.depends("workshop_visit_ids.state")
    def _compute_workshop_visit_count(self):
        for vehicle in self:
            visits = vehicle.workshop_visit_ids
            vehicle.workshop_visit_count = len(visits)
            open_visits = visits.filtered(lambda v: v.state not in ("delivered", "cancelled"))
            vehicle.current_workshop_visit_id = open_visits[:1]

    def action_view_workshop_visits(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "wift_taller_seguimiento.action_fleet_workshop_visit")
        action["domain"] = [("vehicle_id", "=", self.id)]
        action["context"] = {"default_vehicle_id": self.id}
        return action
