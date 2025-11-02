# -*- coding: utf-8 -*-
{
    "name": "Product Barcode Lookup",
    "version": "18.0.1.0.0",
    "summary": "Scan/enter a barcode, fetch details from go-upc.com, and create/update products.",
    "category": "Inventory/Inventory",
    "author": "ChatGPT",
    "license": "LGPL-3",
    "website": "https://example.com",
    "depends": ["product"],
    "data": [
        "security/ir.model.access.csv",
        "views/res_config_settings_views.xml",
        "wizard/barcode_lookup_wizard_views.xml",
        "views/menu.xml",
    ],
    "assets": {},
    "installable": True,
    "application": False,
}
