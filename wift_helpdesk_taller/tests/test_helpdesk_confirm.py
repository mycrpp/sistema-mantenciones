from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHelpdeskConfirm(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.customer = env["res.partner"].create({"name": "Cliente SpA", "is_company": True, "email": "c@x.cl"})
        cls.workshop = env["res.partner"].create({"name": "Taller Uno", "is_workshop": True})
        brand = env["fleet.vehicle.model.brand"].create({"name": "Toyota"})
        model = env["fleet.vehicle.model"].create({"name": "Hilux", "brand_id": brand.id})
        cls.vehicle = env["fleet.vehicle"].create({
            "model_id": model.id, "license_plate": "ABCD12", "driver_id": cls.customer.id})
        cls.team = env["helpdesk.team"].create({"name": "Mantenciones"})
        cls.stage_new = env["helpdesk.stage"].search([], limit=1) or env["helpdesk.stage"].create({"name": "Nuevo", "sequence": 1})
        cls.stage_ok = env["helpdesk.stage"].create({"name": "Confirmado", "sequence": 50})
        env.company.write({"workshop_helpdesk_team_id": cls.team.id, "workshop_confirm_stage_id": cls.stage_ok.id})

    def _request(self):
        visit = self.env["fleet.workshop.visit"].create({
            "vehicle_id": self.vehicle.id, "workshop_id": self.workshop.id,
            "state": "requested", "request_type": "maintenance", "is_portal_request": True,
            "reason": "Mantención 30.000 km"})
        visit._after_portal_request()
        return visit

    def test_ticket_created_and_stage_confirms(self):
        visit = self._request()
        ticket = visit.helpdesk_ticket_id
        self.assertTrue(ticket)
        self.assertEqual(ticket.team_id, self.team)
        self.assertEqual(ticket.workshop_visit_id, visit)
        self.assertIn("ABCD-12", ticket.name)
        ticket.stage_id = self.stage_ok
        self.assertEqual(visit.state, "scheduled")
        self.assertEqual(visit.update_ids.filtered(lambda u: u.state == "scheduled").notified_channels, "Correo")

    def test_button_confirms_and_moves_stage(self):
        visit = self._request()
        visit.helpdesk_ticket_id.action_confirm_workshop_maintenance()
        self.assertEqual(visit.state, "scheduled")
        self.assertEqual(visit.helpdesk_ticket_id.stage_id, self.stage_ok)

    def test_confirm_from_visit_moves_ticket(self):
        visit = self._request()
        visit.action_confirm_maintenance()
        self.assertEqual(visit.helpdesk_ticket_id.stage_id, self.stage_ok)

    def test_no_team_no_ticket(self):
        self.env.company.workshop_helpdesk_team_id = False
        self.assertFalse(self._request().helpdesk_ticket_id)
