from odoo import api, fields, models

DOCUMENT_TYPES = [
    ("contract", "Contrato firmado"),
    ("circulation", "Permiso de circulación"),
    ("registration", "Padrón"),
    ("technical", "Revisión técnica"),
    ("soap", "SOAP"),
    ("other", "Otro documento"),
]


class FleetVehicleDocument(models.Model):
    _name = "fleet.vehicle.document"
    _description = "Documento del vehículo"
    _order = "doc_type, expiration_date desc, id desc"

    vehicle_id = fields.Many2one(
        "fleet.vehicle", string="Vehículo", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="vehicle_id.company_id", store=True)
    license_plate = fields.Char(related="vehicle_id.license_plate_display", string="Patente")
    doc_type = fields.Selection(DOCUMENT_TYPES, string="Tipo", required=True, default="contract")
    name = fields.Char(string="Nombre", compute="_compute_name", store=True, readonly=False)
    file = fields.Binary(string="Archivo", attachment=True, required=True)
    file_name = fields.Char(string="Nombre del archivo")
    issue_date = fields.Date(string="Fecha de emisión")
    expiration_date = fields.Date(string="Vence")
    is_expired = fields.Boolean(string="Vencido", compute="_compute_is_expired")
    visible_on_portal = fields.Boolean(string="Visible para el cliente", default=True)

    @api.depends("doc_type")
    def _compute_name(self):
        labels = dict(DOCUMENT_TYPES)
        for doc in self:
            if not doc.name:
                doc.name = labels.get(doc.doc_type)

    @api.depends("expiration_date")
    def _compute_is_expired(self):
        today = fields.Date.context_today(self)
        for doc in self:
            doc.is_expired = bool(doc.expiration_date and doc.expiration_date < today)
