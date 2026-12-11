from odoo import models


class ResCompany(models.Model):
    _inherit = "res.company"

    def _get_environment_type(self):
        # El padrón sólo se lee: puede ir al ARCA real aunque la base factura en homologación (testing).
        # La consulta pasa el ambiente en el contexto; la factura electrónica no lo pasa y no cambia.
        ambiente = self.env.context.get("yg_padron_ambiente")
        if ambiente in ("production", "testing"):
            return ambiente
        return super()._get_environment_type()

    def _yg_padron_ambiente(self):
        """Ambiente para el padrón: parámetro `yaguven_padron_arca.ambiente` o, vacío, el de la empresa."""
        self.ensure_one()
        param = self.env["ir.config_parameter"].sudo().get_param("yaguven_padron_arca.ambiente") or ""
        return param if param in ("production", "testing") else super()._get_environment_type()
