from odoo import api, models

# Servicios de padrón de ARCA. La clave es el nombre del servicio en WSAA (el que se autoriza en el
# Administrador de Relaciones); el valor, la dirección del servicio SOAP por ambiente.
PADRON_WS = {
    "ws_sr_constancia_inscripcion": {
        "production": "https://aws.afip.gov.ar/sr-padron/webservices/personaServiceA5",
        "testing": "https://awshomo.afip.gov.ar/sr-padron/webservices/personaServiceA5",
    },
    "ws_sr_padron_a13": {
        "production": "https://aws.afip.gov.ar/sr-padron/webservices/personaServiceA13",
        "testing": "https://awshomo.afip.gov.ar/sr-padron/webservices/personaServiceA13",
    },
}


class L10nArAfipwsConnection(models.Model):
    _inherit = "l10n_ar.afipws.connection"

    def _get_l10n_ar_afip_ws(self):
        # Suma los padrones a la lista de servicios: así la conexión nativa guarda su token (12 h) igual
        # que el de la factura electrónica, sin pedir uno nuevo en cada consulta.
        return super()._get_l10n_ar_afip_ws() + [
            ("ws_sr_constancia_inscripcion", "Padrón: constancia de inscripción (A5)"),
            ("ws_sr_padron_a13", "Padrón A13"),
        ]

    @api.model
    def _l10n_ar_get_afip_ws_url(self, afip_ws, environment_type):
        if afip_ws in PADRON_WS:
            return PADRON_WS[afip_ws].get(environment_type)
        return super()._l10n_ar_get_afip_ws_url(afip_ws, environment_type)
