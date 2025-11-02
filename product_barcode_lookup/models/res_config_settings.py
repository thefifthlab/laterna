# -*- coding: utf-8 -*-
from odoo import api, fields, models

class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    go_upc_api_key = fields.Char(string="GO-UPC API Key", config_parameter="product_barcode_lookup.go_upc_api_key")
    go_upc_timeout = fields.Integer(string="GO-UPC Timeout (sec)", default=10, config_parameter="product_barcode_lookup.go_upc_timeout")
