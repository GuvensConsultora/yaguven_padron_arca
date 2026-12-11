{
    "name": "Yagüven — Consulta del padrón de ARCA desde el contacto",
    "version": "20.0.1.0.0",
    "category": "Accounting/Localizations",
    "summary": "Botón «Consultar en ARCA» en el contacto: constancia de inscripción (A5) y padrón A13, con revisión antes de guardar.",
    "description": """
Consulta el padrón de ARCA por CUIT con el certificado de la empresa (el mismo de la factura electrónica):

* Primero la constancia de inscripción (ws_sr_constancia_inscripcion), que trae los impuestos y de ahí la
  condición frente al IVA.
* Si ARCA no entrega la constancia (por ejemplo, CUIT sin domicilio fiscal electrónico), consulta el padrón
  A13 (ws_sr_padron_a13) para nombre y domicilio, y avisa que la condición de IVA no se pudo obtener.
* Abre un asistente que muestra lo que hay en el sistema al lado de lo que informa ARCA; se guarda sólo lo
  que el usuario tilda. Deja una nota en el historial del contacto.

Requiere que el certificado de la empresa esté autorizado en ARCA para los dos servicios
(Administrador de Relaciones de Clave Fiscal).
""",
    "author": "Yagüven C.G.",
    "website": "https://yaguven.com",
    "license": "LGPL-3",
    "depends": ["l10n_ar_edi", "contacts"],
    "data": [
        "security/ir.model.access.csv",
        "wizard/padron_arca_wizard_views.xml",
        "views/res_partner_views.xml",
    ],
    "installable": True,
}
