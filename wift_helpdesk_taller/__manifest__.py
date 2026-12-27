{
    "name": "Wift - Confirmar mantenciones desde Helpdesk",
    "summary": "Cada solicitud de mantención del portal crea un ticket; al confirmarlo se avisa al cliente.",
    "version": "19.0.1.0.0",
    "category": "Services/Helpdesk",
    "author": "Wift",
    "license": "OEEL-1",
    "depends": ["wift_taller_seguimiento", "helpdesk"],
    "data": [
        "views/helpdesk_ticket_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "auto_install": True,
    "installable": True,
}
