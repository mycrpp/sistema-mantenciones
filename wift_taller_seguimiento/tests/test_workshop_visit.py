from odoo import http
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestWorkshopVisit(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.customer = env["res.partner"].create({"name": "Cliente Uno SpA", "is_company": True})
        cls.other_customer = env["res.partner"].create({"name": "Cliente Dos SpA", "is_company": True})
        cls.portal_user = new_test_user(env, login="cliente1", groups="base.group_portal",
                                        password="cliente1cliente1")
        cls.portal_user.partner_id.parent_id = cls.customer
        cls.other_portal_user = new_test_user(env, login="cliente2", groups="base.group_portal",
                                              password="cliente2cliente2")
        cls.other_portal_user.partner_id.parent_id = cls.other_customer
        cls.workshop = env["res.partner"].create({
            "name": "Taller Los Andes", "is_workshop": True, "is_company": True,
            "street": "Av. Vicuña Mackenna 1234", "city": "Santiago",
            "country_id": env.ref("base.cl").id, "phone": "+56 2 2345 6789",
        })
        brand = env["fleet.vehicle.model.brand"].create({"name": "Toyota"})
        model = env["fleet.vehicle.model"].create({"name": "Hilux", "brand_id": brand.id})
        cls.vehicle = env["fleet.vehicle"].create({
            "model_id": model.id, "license_plate": "ABCD12", "driver_id": cls.customer.id,
        })
        cls.visit = env["fleet.workshop.visit"].create({
            "vehicle_id": cls.vehicle.id,
            "workshop_id": cls.workshop.id,
            "reason": "Ruido en frenos",
        })

    def test_defaults_and_state_updates(self):
        visit = self.visit
        self.assertTrue(visit.name.startswith("TAL/"))
        self.assertEqual(visit.partner_id, self.customer)
        self.assertIn("Vicuña Mackenna", visit.workshop_address)
        self.assertEqual(len(visit.update_ids), 1)
        visit.action_diagnosis()
        visit.action_in_repair()
        self.assertEqual(visit.progress, 60)
        self.assertEqual(len(visit.update_ids), 3)
        self.env["fleet.workshop.visit.update"].create({
            "visit_id": visit.id, "title": "Pastillas cambiadas",
            "description": "Se reemplazaron las pastillas delanteras."})
        self.assertEqual(len(visit.update_ids), 4)
        visit.action_quality_check()
        visit.action_ready()
        visit.action_delivered()
        self.assertTrue(visit.date_out)
        self.assertEqual(self.vehicle.workshop_visit_count, 1)

    def test_plate_format(self):
        from odoo.addons.wift_taller_seguimiento.models.plate import format_plate
        self.assertEqual(format_plate("HJWR12"), "HJWR-12")
        self.assertEqual(format_plate("hjwr-12"), "HJWR-12")
        self.assertEqual(format_plate("AB 1234"), "AB-1234")
        self.assertEqual(format_plate("X9Y"), "X9Y")
        self.assertEqual(self.visit.license_plate, "ABCD-12")
        self.assertEqual(self.vehicle.license_plate_display, "ABCD-12")
        Visit = self.env["fleet.workshop.visit"]
        for term in ("ABCD-12", "abcd12", "CD-1", "ABCD"):
            self.assertIn(self.visit, Visit.search([("license_plate", "ilike", term)]), term)
        self.assertNotIn(self.visit, Visit.search([("license_plate", "ilike", "ZZZZ")]))

    def test_portal_access_rules(self):
        Visit = self.env["fleet.workshop.visit"]
        self.assertEqual(Visit.with_user(self.portal_user).search([]), self.visit)
        self.assertFalse(Visit.with_user(self.other_portal_user).search([]))
        with self.assertRaises(AccessError):
            self.visit.with_user(self.other_portal_user).read(["name"])
        with self.assertRaises(AccessError):
            self.visit.with_user(self.portal_user).write({"state": "ready"})
        hidden = self.env["fleet.workshop.visit.update"].create({
            "visit_id": self.visit.id, "title": "Nota interna", "visible_on_portal": False})
        self.assertNotIn(hidden, self.env["fleet.workshop.visit.update"].with_user(
            self.portal_user).search([]))

    def test_portal_pages(self):
        self.env["fleet.workshop.visit.update"].create({
            "visit_id": self.visit.id, "title": "Diagnóstico listo",
            "description": "Se requiere cambio de pastillas."})
        self.env["fleet.workshop.visit.update"].create({
            "visit_id": self.visit.id, "title": "Nota interna secreta", "visible_on_portal": False})
        self.authenticate("cliente1", "cliente1cliente1")
        res = self.url_open("/my/taller")
        self.assertEqual(res.status_code, 200)
        self.assertIn("ABCD-12", res.text)
        self.assertIn("Taller Los Andes", res.text)
        res = self.url_open("/my/taller/%s" % self.visit.id)
        self.assertEqual(res.status_code, 200)
        self.assertIn("Vicuña Mackenna 1234", res.text)
        self.assertIn("Diagnóstico listo", res.text)
        self.assertNotIn("Nota interna secreta", res.text)
        res = self.url_open("/my/home")
        self.assertIn("Mis autos en taller", res.text)
        # Desde la flota: /my/taller?auto=<patente> abre el ingreso en curso del auto
        res = self.url_open("/my/taller?auto=abcd12")
        self.assertIn("/my/taller/%s" % self.visit.id, res.url)
        # Otro cliente no puede ver el ingreso
        self.authenticate("cliente2", "cliente2cliente2")
        res = self.url_open("/my/taller/%s" % self.visit.id)
        self.assertNotIn("ABCD-12", res.text)

    def test_portal_nav_sections(self):
        self.authenticate("cliente1", "cliente1cliente1")
        res = self.url_open("/my/taller")
        for label in ("Inicio", "Evaluación", "Flota", "En taller", "Facturas",
                      "Gastos", "Casos", "Siniestros"):
            self.assertIn(label, res.text)
        self.assertNotIn(">Dashboard GPS<", res.text)
        self.customer.portal_dashboard_enabled = True
        res = self.url_open("/my/taller")
        self.assertIn(">Dashboard GPS<", res.text)

    def test_portal_maintenance_request(self):
        """Un cliente pide una mantención desde el portal: se crea el ingreso agendado
        y se avisa al taller y al encargado del vehículo."""
        manager = new_test_user(self.env, login="jefe_flota", groups="fleet.fleet_group_manager",
                                email="jefe.flota@example.com", name="Jefe de Flota")
        self.vehicle.manager_id = manager
        self.workshop.email = "taller.losandes@example.com"
        self.portal_user.partner_id.email = "cliente1@example.com"
        Visit = self.env["fleet.workshop.visit"]

        self.authenticate("cliente1", "cliente1cliente1")
        res = self.url_open("/my/mantenciones/nueva?patente=abcd-12")
        self.assertEqual(res.status_code, 200)
        self.assertIn("ABCD-12", res.text)
        self.assertIn("Taller Los Andes", res.text)
        # La sección Mantenciones es aparte: En taller queda como antes
        self.assertIn("Solicitar mantención", self.url_open("/my/mantenciones").text)
        self.assertNotIn("Solicitar mantención", self.url_open("/my/taller").text)

        before = Visit.search([])
        res = self.url_open("/my/mantenciones/nueva", data={
            "csrf_token": http.Request.csrf_token(self),
            "vehicle_id": str(self.vehicle.id),
            "workshop_id": str(self.workshop.id),
            "date_in": str(Visit._min_request_date()),
            "region_id": str(self.env.ref("base.state_cl_05").id),
            "odometer": "45000",
            "reason": "Mantención de los 45.000 km",
        }, files={"attachments": ("tablero.jpg", b"\xff\xd8\xff fake", "image/jpeg")})
        self.assertEqual(res.status_code, 200)
        visit = Visit.search([]) - before
        self.assertEqual(len(visit), 1)
        self.assertIn("/my/taller/%s" % visit.id, res.url)
        self.assertIn("Recibimos tu solicitud", res.text)
        self.assertEqual(visit.state, "requested")
        self.assertIn("Solicitud recibida", res.text)
        self.assertFalse(visit.needs_transfer)
        self.assertFalse(visit.transfer_task_id)
        self.assertEqual(visit.request_type, "maintenance")
        self.assertTrue(visit.is_portal_request)
        self.assertEqual(visit.partner_id, self.customer)
        self.assertEqual(visit.requested_by_id, self.portal_user.partner_id)
        self.assertEqual(visit.user_id, manager)
        self.assertEqual(visit.odometer, 45000)
        self.assertEqual(visit.update_ids.attachment_ids.mapped("name"), ["tablero.jpg"])

        # Aviso: nota interna dirigida al taller y al encargado (no al cliente)
        note = visit.message_ids.filtered(lambda m: (m.subject or "").startswith("Mantención solicitada"))
        self.assertEqual(len(note), 1)
        self.assertEqual(note.partner_ids, self.workshop | manager.partner_id)
        self.assertIn("ABCD-12", note.subject)
        self.assertIn(self.workshop, visit.message_partner_ids)
        self.assertIn(manager.partner_id, visit.message_partner_ids)
        self.assertEqual(visit.activity_ids.user_id, manager)

        # Otro cliente no puede pedir mantención para un vehículo ajeno
        self.authenticate("cliente2", "cliente2cliente2")
        res = self.url_open("/my/mantenciones/nueva", data={
            "csrf_token": http.Request.csrf_token(self),
            "vehicle_id": str(self.vehicle.id),
            "workshop_id": str(self.workshop.id),
            "reason": "Intento",
        })
        self.assertNotIn("ABCD-12", res.text)
        self.assertEqual(Visit.search_count([("reason", "=", "Intento")]), 0)

        # Listado de mantenciones y filtros
        self.authenticate("cliente1", "cliente1cliente1")
        res = self.url_open("/my/mantenciones")
        self.assertIn("Mantención de los 45.000 km", res.text)
        self.assertNotIn("Ruido en frenos", res.text)  # la reparación sigue solo en En taller
        self.assertIn("Mantención de los 45.000 km",
                      self.url_open("/my/mantenciones?filterby=requested&q=abcd").text)
        self.assertNotIn("Mantención de los 45.000 km",
                         self.url_open("/my/mantenciones?filterby=done").text)
        self.assertNotIn("Mantención de los 45.000 km",
                         self.url_open("/my/mantenciones?q=ZZZZ99").text)
        other_workshop = self.env["res.partner"].create({"name": "Otro Taller", "is_workshop": True})
        self.assertNotIn("Mantención de los 45.000 km",
                         self.url_open("/my/mantenciones?taller=%s" % other_workshop.id).text)
        # En taller: filtro por tipo
        res = self.url_open("/my/taller?filterby=all&tipo=repair")
        self.assertIn('href="/my/taller/%s' % self.visit.id, res.text)
        self.assertNotIn('href="/my/taller/%s' % visit.id, res.text)
        res = self.url_open("/my/taller?filterby=all&tipo=maintenance&q=ABCD-12")
        self.assertIn('href="/my/taller/%s' % visit.id, res.text)
        self.assertNotIn('href="/my/taller/%s' % self.visit.id, res.text)

    def test_portal_vehicle_contract_and_documents(self):
        """Ficha del auto desde la flota: contrato, próxima mantención y documentos descargables."""
        import base64
        self.vehicle.write({
            "contracted_km": 120000, "next_maintenance_km": 60000,
            "next_maintenance_date": "2027-02-15",
        })
        self.env["fleet.vehicle.log.contract"].create({
            "vehicle_id": self.vehicle.id, "ins_ref": "CT-2025-0042",
            "start_date": "2025-03-01", "expiration_date": "2028-03-01",
        })
        soap = self.env["fleet.vehicle.document"].create({
            "vehicle_id": self.vehicle.id, "doc_type": "soap", "file_name": "soap-ABCD12.pdf",
            "file": base64.b64encode(b"%PDF-1.4 soap"), "expiration_date": "2027-03-31",
        })
        hidden = self.env["fleet.vehicle.document"].create({
            "vehicle_id": self.vehicle.id, "doc_type": "other", "name": "Informe interno",
            "file": base64.b64encode(b"secreto"), "visible_on_portal": False,
        })
        self.assertEqual(soap.name, "SOAP")

        self.authenticate("cliente1", "cliente1cliente1")
        res = self.url_open("/my/flota?patente=abcd-12")
        self.assertIn("/my/flota/%s" % self.vehicle.id, res.url)
        for text in ("ABCD-12", "CT-2025-0042", "120.000", "60.000", "SOAP", "Ver en el taller"):
            self.assertIn(text, res.text)
        self.assertNotIn("Informe interno", res.text)
        res = self.url_open("/my/flota/%s/documento/%s" % (self.vehicle.id, soap.id))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.content, b"%PDF-1.4 soap")
        self.assertIn("attachment", res.headers.get("Content-Disposition", ""))
        res = self.url_open("/my/flota/%s/documento/%s" % (self.vehicle.id, hidden.id))
        self.assertEqual(res.status_code, 404)

        # Otro cliente no ve la ficha ni descarga documentos
        self.authenticate("cliente2", "cliente2cliente2")
        res = self.url_open("/my/flota/%s" % self.vehicle.id)
        self.assertNotIn("CT-2025-0042", res.text)
        res = self.url_open("/my/flota/%s/documento/%s" % (self.vehicle.id, soap.id))
        self.assertEqual(res.status_code, 404)

    def test_customer_notifications(self):
        """Cada novedad visible (incluidos los cambios de estado) avisa al cliente por el canal elegido."""
        Update = self.env["fleet.workshop.visit.update"]
        Notification = self.env["mail.notification"]
        self.customer.email = "flota@clienteuno.cl"
        contact = self.env["res.partner"].create({
            "name": "Jefa de Flota", "email": "jefa@clienteuno.cl", "parent_id": self.customer.id,
            "phone": "+56 9 1234 5678"})

        def notified(update):
            msg = self.visit.message_ids.filtered(lambda m: m.subject and update.title in m.subject)[:1]
            return Notification.search([("mail_message_id", "=", msg.id),
                                        ("notification_type", "=", "email")]).res_partner_id

        # Por defecto: correo a la empresa cliente, también en cambios de estado
        self.visit.action_diagnosis()
        state_update = self.visit.update_ids.filtered(lambda u: u.is_state_change and u.state == "diagnosis")
        self.assertEqual(state_update.title, "En diagnóstico")
        self.assertEqual(state_update.notified_channels, "Correo")
        self.assertIn(self.customer, notified(state_update))
        msg = self.visit.message_ids.filtered(lambda m: m.subject and "En diagnóstico" in m.subject)
        self.assertIn("ABCD-12", msg.subject)
        self.assertIn("Ver el seguimiento", msg.body)

        # Notas internas: no se avisa
        internal = Update.create({"visit_id": self.visit.id, "title": "Nota interna", "visible_on_portal": False})
        self.assertFalse(internal.notified_channels)
        self.assertFalse(notified(internal))

        # Contactos elegidos por el cliente
        self.customer.workshop_notify_partner_ids = contact
        up = Update.create({"visit_id": self.visit.id, "title": "Pastillas cambiadas", "description": "Listo."})
        self.assertEqual(notified(up), contact)

        # WhatsApp sin conector instalado: sigue llegando el correo
        self.customer.workshop_notify_channel = "both"
        up = Update.create({"visit_id": self.visit.id, "title": "Lavado incluido"})
        self.assertEqual(up.notified_channels, "Correo")

        # Sin avisos
        self.customer.workshop_notify_channel = "none"
        up = Update.create({"visit_id": self.visit.id, "title": "Sin aviso"})
        self.assertFalse(up.notified_channels)
        self.assertFalse(notified(up))

    def _post_request(self, **extra):
        data = {
            "csrf_token": http.Request.csrf_token(self),
            "vehicle_id": str(self.vehicle.id),
            "workshop_id": str(self.workshop.id),
            "date_in": str(self.env["fleet.workshop.visit"]._min_request_date()),
            "region_id": str(self.env.ref("base.state_cl_13").id),
            "city": "Santiago",
            "reason": "Mantención 60.000 km",
        }
        data.update(extra)
        return self.url_open("/my/mantenciones/nueva", data=data)

    def test_request_date_and_transfer_rules(self):
        """Fecha desde 2 semanas; traslado solo para Estándar/Premium/VIP en Santiago."""
        Visit = self.env["fleet.workshop.visit"]
        Task = self.env["project.task"]
        self.authenticate("cliente1", "cliente1cliente1")

        # Fecha antes de dos semanas: rechazada
        from datetime import timedelta
        too_soon = Visit._min_request_date() - timedelta(days=1)
        res = self._post_request(date_in=str(too_soon), reason="Muy pronto")
        self.assertIn("para alcanzar a coordinar", res.text)
        self.assertFalse(Visit.search([("reason", "=", "Muy pronto")]))
        res = self.url_open("/my/mantenciones/nueva")
        self.assertIn('min="%s"' % Visit._min_request_date(), res.text)

        # Operativo en Santiago: sin traslado ni direcciones
        self.customer.fleet_customer_tier = "operativo"
        self._post_request(reason="Operativo RM")
        visit = Visit.search([("reason", "=", "Operativo RM")])
        self.assertFalse(visit.needs_transfer)
        self.assertFalse(visit.transfer_task_id)

        # Estándar en otra región: sin traslado
        self.customer.fleet_customer_tier = "estandar"
        self._post_request(reason="Estandar region", region_id=str(self.env.ref("base.state_cl_08").id))
        self.assertFalse(Visit.search([("reason", "=", "Estandar region")]).needs_transfer)

        # Estándar en Santiago: pide direcciones (obligatorias)
        res = self._post_request(reason="Sin direcciones")
        self.assertIn("Indica dónde retiramos el vehículo", res.text)
        self.assertFalse(Visit.search([("reason", "=", "Sin direcciones")]))

        # VIP en Santiago con direcciones: traslado y tarea en el proyecto Traslados
        self.customer.fleet_customer_tier = "vip"
        self._post_request(reason="VIP traslado", pickup_address="Av. Apoquindo 3000, Las Condes",
                           same_return="1")
        visit = Visit.search([("reason", "=", "VIP traslado")])
        self.assertTrue(visit.needs_transfer)
        self.assertEqual(visit.return_address, "Av. Apoquindo 3000, Las Condes")
        task = visit.transfer_task_id
        self.assertTrue(task)
        self.assertEqual(task.project_id.name, "Traslados")
        self.assertIn("ABCD-12", task.name)
        self.assertIn("Apoquindo", task.description)
        self.assertEqual(Task.search_count([("project_id", "=", task.project_id.id)]), 1)

        # Proyecto elegido en Ajustes
        project = self.env["project.project"].create({"name": "Logística de traslados"})
        self.env.company.workshop_transfer_project_id = project
        self._post_request(reason="VIP proyecto", pickup_address="Calle 1", return_address="Calle 2")
        self.assertEqual(Visit.search([("reason", "=", "VIP proyecto")]).transfer_task_id.project_id, project)

    def test_confirm_maintenance_notifies_customer(self):
        """Solicitado -> Confirmado avisa al cliente."""
        self.customer.email = "flota@clienteuno.cl"
        visit = self.env["fleet.workshop.visit"].create({
            "vehicle_id": self.vehicle.id, "workshop_id": self.workshop.id,
            "state": "requested", "request_type": "maintenance",
        })
        requested = visit.update_ids.filtered(lambda u: u.state == "requested")
        self.assertEqual(requested.title, "Solicitado")
        self.assertEqual(requested.notified_channels, "Correo")
        visit.action_confirm_maintenance()
        self.assertEqual(visit.state, "scheduled")
        confirmed = visit.update_ids.filtered(lambda u: u.state == "scheduled")
        self.assertEqual(confirmed.title, "Confirmado")
        self.assertEqual(confirmed.notified_channels, "Correo")
        msg = visit.message_ids.filtered(lambda m: m.subject and "Confirmado" in m.subject)
        self.assertTrue(msg)
        # Confirmar dos veces no duplica
        visit.action_confirm_maintenance()
        self.assertEqual(len(visit.update_ids.filtered(lambda u: u.state == "scheduled")), 1)

    def test_gps_km_maintenance_alert(self):
        env = self.env
        km_field = env["ir.model.fields"].create({
            "name": "x_km_gps", "field_description": "Km GPS", "ttype": "integer",
            "model_id": env.ref("project.model_project_task").id, "state": "manual",
        })
        project = env["project.project"].create({"name": "GPS patentes"})
        company = env.company
        company.write({
            "workshop_gps_project_id": project.id,
            "workshop_gps_km_field_id": km_field.id,
            "workshop_maintenance_alert_km": 2000,
        })
        self.customer.email = "flota@cliente1.cl"
        manager = new_test_user(env, login="encargado_flota", groups="fleet.fleet_group_manager")
        self.vehicle.write({"next_maintenance_km": 50000, "manager_id": manager.id})
        task = env["project.task"].create({"name": "ABCD-12 Hilux", "project_id": project.id, "x_km_gps": 40000})
        # Lejos de la mantención: no hay aviso
        env["fleet.vehicle"]._cron_maintenance_km_alert()
        self.assertEqual(self.vehicle.gps_odometer, 40000)
        self.assertEqual(self.vehicle.gps_task_id, task)
        self.assertEqual(self.vehicle.km_to_maintenance, 10000)
        self.assertFalse(self.vehicle.maintenance_alert_km_sent)

        # El GPS actualiza la tarea: faltan 1.500 km -> aviso inmediato al cliente y al encargado
        task.x_km_gps = 48500
        self.assertEqual(self.vehicle.gps_odometer, 48500)
        self.assertEqual(self.vehicle.maintenance_alert_km_sent, 50000)
        alert = self.vehicle.message_ids.filtered(lambda m: "se acerca tu mantención" in (m.subject or ""))
        self.assertEqual(len(alert), 1)
        self.assertIn(self.customer, alert.partner_ids)
        self.assertIn("/my/mantenciones/nueva?patente=ABCD-12", str(alert.body))
        activity = self.vehicle.activity_ids.filtered(lambda a: a.user_id == manager)
        self.assertEqual(len(activity), 1)
        self.assertIn("1.500", activity.summary)

        # No se repite para el mismo km de mantención
        task.x_km_gps = 48900
        env["fleet.vehicle"]._cron_maintenance_km_alert()
        alerts = self.vehicle.message_ids.filtered(lambda m: "se acerca tu mantención" in (m.subject or ""))
        self.assertEqual(len(alerts), 1)

        # Nueva meta de mantención: vuelve a avisar, salvo que ya haya una mantención pedida
        self.vehicle.next_maintenance_km = 60000
        env["fleet.workshop.visit"].create({
            "vehicle_id": self.vehicle.id, "workshop_id": self.workshop.id,
            "request_type": "maintenance", "state": "requested",
        })
        task.x_km_gps = 58500
        self.assertEqual(self.vehicle.maintenance_alert_km_sent, 50000)

    def test_in_maintenance_and_pickup_notifications(self):
        """En mantención y hora de retiro avisan al cliente, con texto según haya traslado o no."""
        self.customer.email = "flota@clienteuno.cl"
        self.customer.tz = "America/Santiago"
        Visit = self.env["fleet.workshop.visit"]
        visit = Visit.create({
            "vehicle_id": self.vehicle.id, "workshop_id": self.workshop.id,
            "state": "scheduled", "request_type": "maintenance",
        })
        visit.action_in_repair()
        in_maint = visit.update_ids.filtered(lambda u: u.state == "in_repair")
        self.assertEqual(in_maint.title, "En mantención")
        self.assertIn("ABCD-12", in_maint.description)
        self.assertIn("Taller Los Andes", in_maint.description)
        self.assertEqual(in_maint.notified_channels, "Correo")

        # Sin traslado (operativo o fuera de Santiago): retiro en el taller
        visit.pickup_datetime = "2027-01-15 20:30:00"  # 17:30 en Santiago
        pickup = visit.update_ids.filtered(lambda u: u.title == "Hora de retiro en el taller")
        self.assertEqual(len(pickup), 1)
        self.assertIn("15-01-2027 a las 17:30", pickup.description)
        self.assertIn("Av. Vicuña Mackenna 1234", pickup.description)
        self.assertEqual(pickup.notified_channels, "Correo")

        # Con traslado: sale hacia la dirección de devolución; texto editable
        self.env.company.workshop_msg_pickup_transfer = "Sale a las {hora} a {direccion_devolucion} {desconocido}"
        transfer = Visit.create({
            "vehicle_id": self.vehicle.id, "workshop_id": self.workshop.id,
            "state": "ready", "request_type": "maintenance",
        })
        transfer.sudo().write({"needs_transfer": True, "return_address": "Los Leones 100, Providencia"})
        transfer.pickup_datetime = "2027-01-15 20:30:00"
        out = transfer.update_ids.filtered(lambda u: u.title == "Hora de salida hacia tu dirección")
        self.assertEqual(out.description, "Sale a las 17:30 a Los Leones 100, Providencia {desconocido}")

        # Una reparación (no mantención) mantiene el texto "En reparación"
        repair = Visit.create({"vehicle_id": self.vehicle.id, "workshop_id": self.workshop.id})
        repair.action_in_repair()
        self.assertEqual(repair.update_ids.filtered(lambda u: u.state == "in_repair").title, "En reparación")
