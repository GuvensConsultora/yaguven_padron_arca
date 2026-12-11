from markupsafe import Markup, escape

from odoo import _, fields, models

SERVICIOS = {
    "ws_sr_constancia_inscripcion": "constancia de inscripción (A5)",
    "ws_sr_padron_a13": "padrón A13",
}


class PadronArcaWizard(models.TransientModel):
    _name = "yaguven.padron.arca.wizard"
    _description = "Datos de ARCA para revisar antes de guardar"

    partner_id = fields.Many2one("res.partner", string="Contacto", required=True, readonly=True)
    servicio = fields.Char(readonly=True)
    servicio_nombre = fields.Char(string="Consultado en", compute="_compute_servicio_nombre")
    aviso = fields.Text(readonly=True)
    line_ids = fields.One2many("yaguven.padron.arca.wizard.line", "wizard_id", string="Datos")

    def _compute_servicio_nombre(self):
        for wiz in self:
            wiz.servicio_nombre = _("ARCA, %s", SERVICIOS.get(wiz.servicio, wiz.servicio or ""))

    def action_aplicar(self):
        """Guarda sólo lo tildado y deja la nota en el historial del contacto (también si no se cambió nada)."""
        self.ensure_one()
        partner = self.partner_id
        tildadas = self.line_ids.filtered("aplicar")
        valores = {}
        for linea in tildadas:
            campo = partner._fields[linea.campo]
            valores[linea.campo] = int(linea.valor_crudo) if campo.type == "many2one" else linea.valor_crudo
        if valores:
            partner.write(valores)

        filas = Markup("").join(
            Markup("<li>%s: %s → <b>%s</b></li>") % (l.etiqueta, l.valor_actual or "—", l.valor_arca)
            for l in tildadas
        )
        cuerpo = Markup("<p>%s</p>") % _("Consulta a %s.", SERVICIOS.get(self.servicio, self.servicio))
        cuerpo += (Markup("<p>%s</p><ul>%s</ul>") % (_("Datos actualizados:"), filas)) if tildadas else \
            Markup("<p>%s</p>") % _("No se cambió ningún dato.")
        if self.aviso:
            cuerpo += Markup("<p>%s</p>") % Markup("<br/>").join(escape(a) for a in self.aviso.splitlines())
        partner.message_post(body=cuerpo, message_type="comment", subtype_xmlid="mail.mt_note")
        return {"type": "ir.actions.act_window_close"}


class PadronArcaWizardLine(models.TransientModel):
    _name = "yaguven.padron.arca.wizard.line"
    _description = "Dato de ARCA: valor actual y valor informado"

    wizard_id = fields.Many2one("yaguven.padron.arca.wizard", required=True, ondelete="cascade")
    campo = fields.Char(required=True, readonly=True)
    etiqueta = fields.Char(string="Dato", readonly=True)
    valor_actual = fields.Char(string="En el sistema", readonly=True)
    valor_arca = fields.Char(string="Según ARCA", readonly=True)
    valor_crudo = fields.Char(readonly=True)
    igual = fields.Boolean(string="Coincide", readonly=True)
    aplicar = fields.Boolean(string="Actualizar")
