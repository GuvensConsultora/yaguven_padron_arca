# Consulta del padrón de ARCA (WS A13) desde la ficha del contacto.
# Por qué no agregamos campos al nativo: el único dato nuevo es "cuándo se
# consultó y qué trajo", y eso vive mejor como nota en el chatter (trazabilidad
# completa, sin columnas nuevas en res_partner ni residuo al desinstalar).
import logging

from markupsafe import Markup
from zeep.helpers import serialize_object

from odoo import _, models
from odoo.exceptions import UserError
from odoo.tools.misc import html_escape

from .l10n_ar_afipws_connection import PADRON_A13

_logger = logging.getLogger(__name__)

# Impuestos del régimen general que definen la condición frente al IVA
IMP_IVA = 30
IMP_IVA_EXENTO = 32

# Según la base, CABA puede estar cargada con cualquiera de estos códigos
CABA_CODES = ('C', 'CABA', 'ABA')


class ResPartner(models.Model):
    _inherit = 'res.partner'

    # -------------------------------------------------------------------
    # Consulta al webservice
    # -------------------------------------------------------------------
    def l10n_ar_padron_query_raw(self, cuit=None):
        """Devuelve la respuesta cruda de ARCA como diccionario.

        Público a propósito: sirve para diagnosticar desde un script sin escribir
        nada en el contacto (útil cuando ARCA cambia la forma de la respuesta).
        """
        self.ensure_one()
        cuit = cuit or self.ensure_vat()
        connection = self.env.company._l10n_ar_get_connection(PADRON_A13)
        client, auth = connection._get_client()
        try:
            response = client.service.getPersona(
                token=auth['Token'],
                sign=auth['Sign'],
                cuitRepresentada=auth['Cuit'],
                idPersona=cuit,
            )
        except Exception as error:
            raise UserError(_(
                'No pudimos consultar el padrón de ARCA para %(name)s (%(cuit)s).\n'
                'Obtuvimos este error: %(error)s',
                name=self.name, cuit=cuit, error=error,
            ))
        data = serialize_object(response, dict) or {}
        # Por qué: según la operación, zeep puede devolver el envoltorio o el nodo
        return data.get('personaReturn', data)

    # -------------------------------------------------------------------
    # Parseo de la respuesta
    # -------------------------------------------------------------------
    def _l10n_ar_padron_state_id(self, domicilio):
        """Resuelve la provincia de Odoo a partir del domicilio fiscal de ARCA."""
        provincia = (domicilio.get('descripcionProvincia') or '').strip()
        states = self.env['res.country.state']
        if not provincia:
            # Sin provincia y sin localidad, ARCA está describiendo CABA
            if not domicilio.get('localidad'):
                return states.search([
                    ('code', 'in', CABA_CODES),
                    ('country_id.code', '=', 'AR'),
                ], limit=1).id
            return False
        state = states.search([
            ('name', 'ilike', provincia),
            ('country_id.code', '=', 'AR'),
        ], limit=1)
        return state.id

    def _l10n_ar_padron_responsibility(self, data):
        """Deduce la condición frente al IVA. Devuelve False si ARCA no alcanza."""
        # Monotributo tiene prioridad: quien está adherido no es responsable inscripto
        if data.get('datosMonotributo'):
            return self.env.ref('l10n_ar.res_RM', raise_if_not_found=False)

        general = data.get('datosRegimenGeneral') or {}
        impuestos = general.get('impuesto') or []
        if isinstance(impuestos, dict):
            impuestos = [impuestos]
        ids = {imp.get('idImpuesto') for imp in impuestos if isinstance(imp, dict)}
        if IMP_IVA in ids:
            return self.env.ref('l10n_ar.res_IVARI', raise_if_not_found=False)
        if IMP_IVA_EXENTO in ids:
            return self.env.ref('l10n_ar.res_IVAE', raise_if_not_found=False)
        return False

    def _l10n_ar_padron_vals(self, data):
        """Traduce la respuesta de ARCA a valores de res.partner.

        Devuelve (vals, avisos). Los avisos son lo que ARCA no permitió deducir:
        se informan al usuario en vez de escribir un valor inventado.
        """
        self.ensure_one()
        generales = data.get('datosGenerales') or {}
        if not generales:
            raise UserError(_(
                'ARCA no devolvió datos para el CUIT %(cuit)s. Verificá el CUIT en '
                'la constancia de inscripción.\nRespuesta: %(data)s',
                cuit=self.vat, data=data,
            ))

        denominacion = generales.get('razonSocial') or ', '.join(
            p for p in (generales.get('apellido'), generales.get('nombre')) if p
        )
        if not denominacion.strip(', '):
            raise UserError(_(
                'ARCA no devolvió el nombre del CUIT %s.', self.vat))

        domicilio = generales.get('domicilioFiscal') or {}
        vals = {'name': denominacion}
        # Por qué condicional: si ARCA no informa un dato, no borramos el que ya está
        if domicilio.get('direccion'):
            vals['street'] = domicilio['direccion']
        if domicilio.get('localidad'):
            vals['city'] = domicilio['localidad']
        if domicilio.get('codPostal'):
            vals['zip'] = str(domicilio['codPostal'])

        avisos = []
        state_id = self._l10n_ar_padron_state_id(domicilio)
        if state_id:
            vals['state_id'] = state_id
        elif domicilio.get('descripcionProvincia'):
            avisos.append(_(
                'No encontramos la provincia “%s” en Odoo: quedó sin cambios.',
                domicilio['descripcionProvincia']))

        responsibility = self._l10n_ar_padron_responsibility(data)
        if responsibility:
            vals['l10n_ar_afip_responsibility_type_id'] = responsibility.id
        else:
            avisos.append(_(
                'ARCA no informa impuestos que definan la condición frente al IVA: '
                'quedó sin cambios, revisala manualmente.'))

        estado = generales.get('estadoClave')
        if estado and estado.upper() != 'ACTIVO':
            avisos.append(_('El CUIT figura en ARCA con estado “%s”.', estado))

        return vals, avisos

    # -------------------------------------------------------------------
    # Acción del botón
    # -------------------------------------------------------------------
    def action_l10n_ar_padron_update(self):
        """Actualiza los contactos seleccionados con los datos del padrón de ARCA."""
        unico = len(self) == 1
        for partner in self:
            try:
                data = partner.l10n_ar_padron_query_raw()
                vals, avisos = partner._l10n_ar_padron_vals(data)
            except UserError as error:
                if unico:
                    raise
                # En lote no cortamos el resto: dejamos el motivo en el contacto
                partner._l10n_ar_padron_log(error_msg=str(error))
                _logger.warning('Padrón ARCA %s: %s', partner.vat, error)
                continue
            partner.write(vals)
            partner._l10n_ar_padron_log(vals=vals, avisos=avisos)
        return True

    def _l10n_ar_padron_log(self, vals=None, avisos=None, error_msg=None):
        """Deja en el chatter qué trajo ARCA (o por qué no se pudo)."""
        self.ensure_one()
        if error_msg:
            body = _('<p><strong>Padrón ARCA</strong>: no pudimos actualizar.</p><p>%s</p>') % (
                html_escape(error_msg))
            self.message_post(
                body=Markup(body), message_type='comment',
                subtype_xmlid='mail.mt_note')
            return

        etiquetas = {
            'name': _('Razón social'), 'street': _('Domicilio'),
            'city': _('Localidad'), 'zip': _('C.P.'), 'state_id': _('Provincia'),
            'l10n_ar_afip_responsibility_type_id': _('Condición IVA'),
        }
        filas = []
        for campo, valor in (vals or {}).items():
            if campo == 'state_id':
                valor = self.state_id.display_name
            elif campo == 'l10n_ar_afip_responsibility_type_id':
                valor = self.l10n_ar_afip_responsibility_type_id.display_name
            filas.append('<tr><td>%s</td><td>%s</td></tr>' % (
                html_escape(etiquetas.get(campo, campo)), html_escape(str(valor))))

        body = _('<p><strong>Actualizado desde el padrón de ARCA</strong> (WS A13)</p>')
        if filas:
            body += '<table class="table table-sm">%s</table>' % ''.join(filas)
        for aviso in (avisos or []):
            body += '<p>⚠ %s</p>' % html_escape(aviso)
        self.message_post(
            body=Markup(body), message_type='comment',
            subtype_xmlid='mail.mt_note')
