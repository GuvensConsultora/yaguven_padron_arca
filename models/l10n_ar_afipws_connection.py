# Suma el WS de padrón A13 a la conexión ARCA nativa de l10n_ar_edi.
# Por qué así: _l10n_ar_get_token_data() del nativo es genérico en el nombre del
# servicio (lo escribe tal cual en el TRA) y _l10n_ar_get_afip_ws_url() está
# documentado por Odoo como punto de extensión para módulos que agregan un WS.
# Así reusamos WSAA, la firma PKCS#7 del certificado y el cache de token (12 hs)
# sin reimplementar criptografía ni depender de pyafipws.
from odoo import _, api, models

PADRON_A13 = 'ws_sr_padron_a13'

A13_WSDL = {
    'production': 'https://aws.afip.gov.ar/sr-padron/webservices/personaServiceA13?WSDL',
    'testing': 'https://awshomo.afip.gov.ar/sr-padron/webservices/personaServiceA13?WSDL',
}


class L10nArAfipwsConnection(models.Model):
    _inherit = 'l10n_ar.afipws.connection'

    def _get_l10n_ar_afip_ws(self):
        """Agrega el padrón A13 a las opciones de webservice de ARCA.

        Tip: se extiende acá y no en account.journal a propósito — el A13 no es un
        WS de facturación y no debe aparecer en el selector de diarios.
        """
        return super()._get_l10n_ar_afip_ws() + [
            (PADRON_A13, _('Padrón ARCA (A13)')),
        ]

    @api.model
    def _l10n_ar_get_afip_ws_url(self, afip_ws, environment_type):
        if afip_ws == PADRON_A13:
            return A13_WSDL.get(environment_type)
        return super()._l10n_ar_get_afip_ws_url(afip_ws, environment_type)
