# Padrón ARCA A13 (`yaguven_padron_arca`)

Actualiza los datos de un contacto desde el padrón de ARCA (ex-AFIP) con un click,
usando el webservice **A13** (`ws_sr_padron_a13`).

## 1. Qué resuelve

Odoo 19 no trae consulta de padrón: la razón social, el domicilio fiscal y la
condición frente al IVA se cargan a mano, contacto por contacto, con el riesgo de
tipeo y de datos desactualizados. Este módulo los trae desde la fuente oficial.

## 2. Cómo se usa

1. **Contactos** → abrir un contacto con CUIT cargado.
2. Botón **"Actualizar desde ARCA"** (arriba, en el encabezado de la ficha).
3. El módulo escribe:

| Campo Odoo | Origen en ARCA |
|---|---|
| Razón social / Nombre | `razonSocial`, o `apellido, nombre` |
| Domicilio | `domicilioFiscal.direccion` |
| Localidad | `domicilioFiscal.localidad` |
| C.P. | `domicilioFiscal.codPostal` |
| Provincia | `domicilioFiscal.descripcionProvincia` |
| Condición frente al IVA | Monotributo, o impuesto 30 (RI) / 32 (Exento) |

Cada consulta queda registrada como **nota interna en el chatter** del contacto,
con el detalle de lo que cambió.

### Qué NO hace

No inventa valores. Si ARCA no informa un dato — provincia inexistente en Odoo,
sin impuestos que definan la condición frente al IVA, CUIT no activo — deja el
campo **como estaba** y lo avisa en la nota del chatter, para revisión manual.

## 3. Requisitos

1. **Certificado ARCA** cargado en la compañía (Contabilidad → Configuración →
   ARCA). Es el mismo que ya se usa para factura electrónica.
2. **Delegación del servicio en ARCA**: en el *Administrador de Relaciones* (con
   clave fiscal del CUIT) hay que habilitarle al certificado el servicio
   **`ws_sr_padron_a13`**, además del `wsfe` de facturación.
   Si falta, ARCA responde *"Computador no autorizado a acceder al servicio"*.

## 4. Diseño técnico

Reusa íntegramente el WSAA nativo de `l10n_ar_edi` (Enterprise):

- `l10n_ar.afipws.connection` — herencia que suma `ws_sr_padron_a13` al selector
  de webservices y su URL WSDL en `_l10n_ar_get_afip_ws_url()`, el punto de
  extensión que Odoo documenta para este caso. El token/sign, la firma PKCS#7 con
  el certificado y el cache de 12 hs son los nativos.
- `res.partner` — `action_l10n_ar_padron_update()` (botón) y
  `l10n_ar_padron_query_raw()`, público a propósito para diagnosticar la respuesta
  cruda de ARCA sin escribir nada en el contacto.

**Sin dependencias externas**: no usa `pyafipws` ni módulos OCA. El cliente SOAP es
`zeep`, ya presente en Odoo. No agrega campos a modelos nativos: la trazabilidad
vive en el chatter, así que la desinstalación no deja residuo.

El WS se agrega en el modelo de conexión y **no** en `account.journal`, para que el
A13 no aparezca como opción de facturación en los diarios.

## 5. Ejercicios de verificación

1. **El WS quedó registrado**: Ajustes → Técnico → *ARCA Webservice Connection*.
   Tras la primera consulta debe existir un registro con WS "Padrón ARCA (A13)"
   y su `expiration_time` a 12 hs.
2. **El dato vino de ARCA y no de Odoo**: cambiá a mano el domicilio de un
   contacto, apretá el botón y verificá que vuelve al de la constancia.
3. **Contraste con la fuente**: compará el resultado con la constancia de
   inscripción del CUIT en el sitio de ARCA.
4. **Trazabilidad**: en el chatter del contacto debe quedar la nota con los campos
   actualizados y los avisos, si hubo.

---
Yagüven C.G.
