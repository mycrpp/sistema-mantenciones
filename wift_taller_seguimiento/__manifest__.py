{
    "name": "Wift - Seguimiento de vehículos en taller",
    "summary": "Permite a los clientes ver en el portal dónde está su vehículo, "
               "el estado de la reparación y las actualizaciones del taller.",
    "version": "19.0.1.0.0",
    "category": "Human Resources/Fleet",
    "author": "Wift",
    "license": "LGPL-3",
    "depends": ["fleet", "portal", "mail", "project"],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "data/ir_sequence_data.xml",
        "data/mail_message_subtype_data.xml",
        "data/ir_cron_data.xml",
        "views/res_partner_views.xml",
        "views/fleet_workshop_visit_views.xml",
        "views/fleet_vehicle_views.xml",
        "views/portal_templates.xml",
        "views/mail_templates.xml",
        "views/res_config_settings_views.xml",
    ],
    "assets": {
        "web.assets_frontend": [
            "wift_taller_seguimiento/static/src/scss/portal_taller.scss",
            "wift_taller_seguimiento/static/src/js/maintenance_request.js",
        ],
    },
    "installable": True,
    "application": False,
}
