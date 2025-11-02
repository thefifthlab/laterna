# -*- coding: utf-8 -*-
import json
import logging
from base64 import b64encode
from requests import Session
from requests.exceptions import RequestException, Timeout
from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

GO_UPC_ENDPOINT = "https://go-upc.com/api/v1/code/{code}"

class BarcodeLookupWizard(models.TransientModel):
    _name = "barcode.lookup.wizard"
    _description = "Barcode Lookup Wizard"

    barcode = fields.Char(string="Barcode / EAN / UPC", required=True)
    name = fields.Char(string="Product Name")
    brand = fields.Char(string="Brand")
    category_name = fields.Char(string="Category (from API)")
    description = fields.Text(string="Description")
    price = fields.Float(string="Price (from API)")
    image_url = fields.Char(string="Image URL")
    api_response = fields.Text(string="Raw API Response", readonly=True)
    state = fields.Selection([("draft", "Draft"), ("fetched", "Fetched")], default="draft")
    product_category_id = fields.Many2one("product.category", string="Odoo Product Category")
    create_new_product = fields.Boolean(string="Create as New Product", default=True, help="If unticked and a product with this barcode exists, it will be updated.")
    product_template_id = fields.Many2one("product.template", string="Matched Product", readonly=True)

    def _get_api_key_and_timeout(self):
        icp = self.env["ir.config_parameter"].sudo()
        api_key = icp.get_param("product_barcode_lookup.go_upc_api_key")
        timeout = int(icp.get_param("product_barcode_lookup.go_upc_timeout", "10"))
        if not api_key:
            raise UserError(_("Please configure the GO-UPC API Key in Settings > General Settings."))
        return api_key, timeout

    def action_fetch(self):
        self.ensure_one()
        api_key, timeout = self._get_api_key_and_timeout()
        url = GO_UPC_ENDPOINT.format(code=self.barcode.strip())
        headers = {"Authorization": f"Bearer {api_key}"}

        try:
            with Session() as s:
                resp = s.get(url, headers=headers, timeout=timeout)
                resp.raise_for_status()
                data = resp.json()
        except Timeout as e:
            _logger.exception("GO-UPC timeout")
            raise UserError(_("Request to GO-UPC timed out after %s seconds.") % timeout) from e
        except RequestException as e:
            _logger.exception("GO-UPC request failed")
            # Provide server-provided message if available
            msg = None
            try:
                msg = resp.text
            except Exception:
                pass
            raise UserError(_("Request to GO-UPC failed: %s") % (msg or str(e))) from e
        except ValueError as e:
            _logger.exception("Invalid JSON from GO-UPC")
            raise UserError(_("GO-UPC returned invalid JSON.")) from e

        # Keep raw response
        self.api_response = json.dumps(data, indent=2, ensure_ascii=False)

        # Try to map common fields defensively
        product = data.get("product") or data.get("item") or data.get("data") or {}
        name = product.get("name") or product.get("title") or data.get("title") or data.get("name")
        brand = product.get("brand") or data.get("brand")
        category = (product.get("category") or product.get("category_name") or product.get("categoryPath") or "")
        description = product.get("description") or data.get("description") or ""
        price = None
        for key in ("price", "price_min", "lowest_price", "salePrice", "retail_price"):
            if isinstance(product.get(key), (int, float)):
                price = float(product.get(key))
                break
            # Sometimes price is like "$12.99"
            val = product.get(key)
            if isinstance(val, str):
                try:
                    val_num = float("".join(ch for ch in val if ch.isdigit() or ch == "."))
                    price = val_num
                    break
                except Exception:
                    pass

        # Image URL guessing
        image_url = product.get("image") or product.get("image_url") or product.get("images", [None])[0] if isinstance(product.get("images"), list) else None
        self.write({
            "name": name or False,
            "brand": brand or False,
            "category_name": category or False,
            "description": description or False,
            "price": price or 0.0,
            "image_url": image_url or False,
            "state": "fetched",
        })

        # Try to find an existing product by barcode
        pt = self.env["product.template"].search([("barcode", "=", self.barcode)], limit=1)
        self.product_template_id = pt.id if pt else False
        return {
            "type": "ir.actions.act_window",
            "res_model": "barcode.lookup.wizard",
            "view_mode": "form",
            "res_id": self.id,
            "target": "new",
        }

    def _download_image(self, url, timeout):
        if not url:
            return False
        try:
            from requests import get
            r = get(url, timeout=timeout)
            r.raise_for_status()
            return b64encode(r.content)
        except Exception:
            _logger.info("Could not download product image from %s", url, exc_info=True)
            return False

    def action_apply(self):
        self.ensure_one()
        if self.state != "fetched":
            raise UserError(_("Fetch product details first."))

        # If exists update, else create
        ProductTemplate = self.env["product.template"].sudo()
        vals = {
            "name": self.name or self.barcode or _("New Product"),
            "barcode": self.barcode,
            "categ_id": self.product_category_id.id or self.env.ref("product.product_category_all").id,
        }
        if self.description:
            vals["description"] = self.description
        if self.price and self.price > 0:
            vals["list_price"] = self.price

        # Image
        api_key, timeout = self._get_api_key_and_timeout()
        img = self._download_image(self.image_url, timeout)
        if img:
            vals["image_1920"] = img

        if not self.create_new_product and self.product_template_id:
            # Update existing
            self.product_template_id.write(vals)
            product = self.product_template_id
        else:
            # If product with barcode exists, update unless forced new
            existing = ProductTemplate.search([("barcode", "=", self.barcode)], limit=1)
            if existing and not self.create_new_product:
                existing.write(vals)
                product = existing
            else:
                product = ProductTemplate.create(vals)

        # Close wizard and open the product
        return {
            "type": "ir.actions.act_window",
            "res_model": "product.template",
            "view_mode": "form",
            "res_id": product.id,
        }
