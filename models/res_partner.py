import html
import logging
import re
import unicodedata

import requests
from lxml import etree

from odoo import _, api, models
from odoo.exceptions import UserError

TIMEOUT_ALTA = 8         # segundos: en la carga de la ficha no se hace esperar más al operador

_logger = logging.getLogger(__name__)

A5 = "ws_sr_constancia_inscripcion"
A13 = "ws_sr_padron_a13"
NAMESPACES = {A5: "http://a5.soap.ws.server.puc.sr/", A13: "http://a13.soap.ws.server.puc.sr/"}
METODOS = {A5: "getPersona_v2", A13: "getPersona"}

IVA = 30                 # impuesto IVA
IVA_EXENTO = 32          # impuesto IVA exento
ACTIVO = ("AC", "ACTIVO")  # ARCA producción informa «AC»
CABA = ("C", "CABA", "ABA")


def _local(elem):
    return etree.QName(elem).localname


def _hijo(elem, nombre):
    if elem is None:
        return None
    return next((c for c in elem if _local(c) == nombre), None)


def _hijos(elem, nombre):
    return [] if elem is None else [c for c in elem if _local(c) == nombre]


def _texto(elem, nombre):
    h = _hijo(elem, nombre)
    return html.unescape(h.text).strip() if h is not None and h.text else ""


def _norm(texto):
    texto = unicodedata.normalize("NFKD", html.unescape(texto or ""))
    return " ".join("".join(c for c in texto if not unicodedata.combining(c)).upper().split())


class ResPartner(models.Model):
    _inherit = "res.partner"

    # ------------------------------------------------------------- alta
    @api.model_create_multi
    def create(self, vals_list):
        # Contacto argentino sin condición de IVA → Consumidor Final (alta rápida desde un presupuesto o la caja).
        # Si después le cargan un CUIT, el onchange de abajo la corrige con lo que informa ARCA.
        if self.env.company.country_id.code == "AR":
            cf = self.env.ref("l10n_ar.res_CF", raise_if_not_found=False)
            ar = self.env.ref("base.ar")
            for vals in vals_list:
                if cf and not vals.get("l10n_ar_afip_responsibility_type_id") and not vals.get("parent_id") \
                        and vals.get("country_id", ar.id) == ar.id:
                    vals["l10n_ar_afip_responsibility_type_id"] = cf.id
        return super().create(vals_list)

    @api.onchange("vat")
    def _onchange_yg_vat_padron(self):
        """Al escribir CUIT o DNI en la ficha (también desde la caja): completa desde ARCA sin frenar la carga."""
        digitos = re.sub(r"\D", "", self.vat or "")
        if not digitos or self.env.company.country_id.code != "AR":
            return
        if 7 <= len(digitos) <= 8:
            self.l10n_ar_afip_responsibility_type_id = self.env.ref("l10n_ar.res_CF")
            return
        if len(digitos) != 11:
            return
        nuevo = not self._origin.id
        try:
            propuesta = self._yg_padron_propuesta(timeout=TIMEOUT_ALTA)
        except Exception as error:  # nunca frena la carga: aviso y sigue a mano
            # Sin ventanas: la caja muestra los avisos de la ficha como diálogo y frenaría al operador.
            _logger.info("Padrón ARCA en la ficha, CUIT %s: %s", digitos, error)
            return
        valores = propuesta["valores"]
        if valores.get("l10n_ar_afip_responsibility_type_id"):
            self.l10n_ar_afip_responsibility_type_id = valores["l10n_ar_afip_responsibility_type_id"]
        elif not self.l10n_ar_afip_responsibility_type_id:
            self.l10n_ar_afip_responsibility_type_id = self.env.ref("l10n_ar.res_CF")
        if nuevo and valores.get("name"):
            self.name = valores["name"]
        if nuevo or not (self.street or self.city):
            for campo in ("street", "city", "zip", "state_id"):
                if valores.get(campo):
                    self[campo] = valores[campo]
            if valores.get("state_id"):
                self.country_id = self.env.ref("base.ar")
        if propuesta["avisos"]:
            _logger.info("Padrón ARCA en la ficha, CUIT %s: %s", digitos, " / ".join(propuesta["avisos"]))

    # ---------------------------------------------------------------- botón
    def action_yg_consultar_arca(self):
        """Consulta ARCA y abre el asistente para revisar y elegir qué guardar."""
        self.ensure_one()
        propuesta = self._yg_padron_propuesta()
        wizard = self.env["yaguven.padron.arca.wizard"].create({
            "partner_id": self.id,
            "servicio": propuesta["servicio"],
            "aviso": "\n".join(propuesta["avisos"]),
            "line_ids": [(0, 0, linea) for linea in self._yg_padron_lineas(propuesta["valores"])],
        })
        return {
            "type": "ir.actions.act_window",
            "name": _("Datos de ARCA"),
            "res_model": "yaguven.padron.arca.wizard",
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "new",
        }

    # ---------------------------------------------------------- consulta
    def _yg_cuit(self):
        cuit = re.sub(r"\D", "", self.vat or "")
        if len(cuit) != 11:
            raise UserError(_("El contacto %s no tiene un CUIT de 11 dígitos cargado.", self.display_name))
        return cuit

    def _yg_padron_consultar(self, servicio, cuit, timeout=60):
        """Devuelve el nodo personaReturn de ARCA. Errores de conexión o de ARCA → UserError legible."""
        company = self.env.company
        ambiente = company._yg_padron_ambiente()
        company = company.with_context(yg_padron_ambiente=ambiente)
        conexion = company._l10n_ar_get_connection(servicio)
        url = conexion._l10n_ar_get_afip_ws_url(servicio, ambiente)
        representada = re.sub(r"\D", "", company.vat or "")
        metodo = METODOS[servicio]
        cuerpo = (
            '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:per="%s">'
            "<soapenv:Body><per:%s><token>%s</token><sign>%s</sign><cuitRepresentada>%s</cuitRepresentada>"
            "<idPersona>%s</idPersona></per:%s></soapenv:Body></soapenv:Envelope>"
        ) % (NAMESPACES[servicio], metodo, conexion.token, conexion.sign, representada, cuit, metodo)
        try:
            resp = requests.post(url, data=cuerpo.encode(), timeout=timeout,
                                 headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": '""'})
        except requests.RequestException as error:
            raise UserError(_("No pudimos comunicarnos con ARCA (%s). Probá de nuevo en unos minutos.", error)) from error
        try:
            raiz = etree.fromstring(resp.content)
        except etree.XMLSyntaxError as error:
            raise UserError(_("ARCA respondió algo que no se puede leer (HTTP %s).", resp.status_code)) from error
        falla = next((e for e in raiz.iter() if _local(e) == "faultstring"), None)
        if falla is not None:
            raise UserError(_("ARCA rechazó la consulta: %s", (falla.text or "").strip()))
        persona = next((e for e in raiz.iter() if _local(e) == "personaReturn"), None)
        if persona is None:
            raise UserError(_("ARCA no devolvió datos para el CUIT %s.", cuit))
        return persona

    def _yg_padron_propuesta(self, timeout=60):
        """Constancia (A5) primero; si ARCA no la entrega, A13 para nombre y domicilio."""
        self.ensure_one()
        cuit = self._yg_cuit()
        avisos = []
        persona = self._yg_padron_consultar(A5, cuit, timeout)
        generales = _hijo(persona, "datosGenerales")
        if generales is not None:
            valores = self._yg_valores_a5(persona, generales, avisos)
            return {"servicio": A5, "valores": valores, "avisos": avisos}
        for nodo in ("errorConstancia", "errorRegimenGeneral", "errorMonotributo"):
            for err in _hijos(_hijo(persona, nodo), "error"):
                if err.text:
                    avisos.append(_("Constancia de ARCA: %s", html.unescape(err.text).strip()))
        persona13 = _hijo(self._yg_padron_consultar(A13, cuit, timeout), "persona")
        if persona13 is None:
            raise UserError("\n".join(avisos) or _("ARCA no devolvió datos para el CUIT %s.", cuit))
        avisos.append(_("La condición frente al IVA no se pudo obtener: el padrón A13 no informa impuestos."))
        return {"servicio": A13, "valores": self._yg_valores_a13(persona13), "avisos": avisos}

    # ----------------------------------------------------------- lectura
    def _yg_valores_a5(self, persona, generales, avisos):
        valores = {"name": _texto(generales, "razonSocial")
                   or " ".join(filter(None, [_texto(generales, "apellido"), _texto(generales, "nombre")]))}
        dom = _hijo(generales, "domicilioFiscal")
        if dom is not None:
            valores.update(self._yg_domicilio(_texto(dom, "direccion"), _texto(dom, "localidad"),
                                              _texto(dom, "codPostal"), _texto(dom, "descripcionProvincia")))
        condicion = self._yg_condicion_iva(persona)
        if condicion:
            valores["l10n_ar_afip_responsibility_type_id"] = condicion
        else:
            avisos.append(_("ARCA no informa IVA, IVA exento ni Monotributo activos: la condición queda para cargar a mano."))
        if _texto(generales, "estadoClave") not in ("", "ACTIVO"):
            avisos.append(_("Estado del CUIT en ARCA: %s", _texto(generales, "estadoClave")))
        return valores

    def _yg_valores_a13(self, persona):
        valores = {"name": _texto(persona, "razonSocial")
                   or " ".join(filter(None, [_texto(persona, "apellido"), _texto(persona, "nombre")]))}
        domicilios = _hijos(persona, "domicilio")
        dom = next((d for d in domicilios if _texto(d, "tipoDomicilio") == "FISCAL"), domicilios[0] if domicilios else None)
        if dom is not None:
            valores.update(self._yg_domicilio(_texto(dom, "direccion"), _texto(dom, "localidad"),
                                              _texto(dom, "codigoPostal"), _texto(dom, "descripcionProvincia")))
        return valores

    def _yg_condicion_iva(self, persona):
        """Misma regla que Manisur: Monotributo > IVA activo (RI) > IVA exento; si no, nada (se carga a mano)."""
        if _hijo(persona, "datosMonotributo") is not None:
            return self.env.ref("l10n_ar.res_RM")
        activos = set()
        for imp in _hijos(_hijo(persona, "datosRegimenGeneral"), "impuesto"):
            if _texto(imp, "estadoImpuesto") in ACTIVO and _texto(imp, "idImpuesto").isdigit():
                activos.add(int(_texto(imp, "idImpuesto")))
        if IVA in activos:
            return self.env.ref("l10n_ar.res_IVARI")
        if IVA_EXENTO in activos:
            return self.env.ref("l10n_ar.res_IVAE")
        return None

    def _yg_domicilio(self, calle, localidad, cp, provincia):
        valores = {"street": calle, "city": localidad, "zip": cp}
        estados = self.env["res.country.state"].search([("country_id.code", "=", "AR")])
        buscado = _norm(provincia)
        if not buscado or "CIUDAD AUTONOMA" in buscado or buscado.startswith("CAPITAL"):
            estado = estados.filtered(lambda s: s.code in CABA)[:1]
        else:
            estado = estados.filtered(lambda s: s.code not in CABA and _norm(s.name) == buscado)[:1]
        if estado:
            valores["state_id"] = estado
        return {k: v for k, v in valores.items() if v}

    # ------------------------------------------------------ comparación
    def _yg_padron_lineas(self, valores):
        """Una línea por dato: lo que hay en el sistema al lado de lo que informa ARCA."""
        etiquetas = {
            "name": _("Nombre / razón social"),
            "l10n_ar_afip_responsibility_type_id": _("Condición frente al IVA"),
            "street": _("Calle"), "city": _("Localidad"), "zip": _("Código postal"), "state_id": _("Provincia"),
        }
        lineas = []
        for campo, etiqueta in etiquetas.items():
            if campo not in valores:
                continue
            nuevo = valores[campo]
            actual = self[campo]
            if hasattr(nuevo, "_name"):
                igual = actual == nuevo
                texto_nuevo, texto_actual, crudo = nuevo.display_name, actual.display_name or "", str(nuevo.id)
            else:
                igual = _norm(actual or "") == _norm(nuevo)
                texto_nuevo, texto_actual, crudo = nuevo, actual or "", nuevo
            lineas.append({
                "campo": campo, "etiqueta": etiqueta, "valor_actual": texto_actual, "valor_arca": texto_nuevo,
                "valor_crudo": crudo, "igual": igual, "aplicar": not igual,
            })
        return lineas
