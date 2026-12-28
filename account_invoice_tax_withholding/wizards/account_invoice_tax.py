from odoo import Command, api, fields, models


class AccountInvoiceTax(models.TransientModel):
    _inherit = "account.invoice.tax"

    @api.model
    def default_get(self, fields):
        # Withholding taxes have no tax line on the bill, so the base wizard does not list them.
        res = super().default_get(fields)
        move = self.env["account.move"].browse(res.get("move_id"))
        product_lines = move.invoice_line_ids.filtered(lambda l: l.display_type == "product")
        withholding_taxes = product_lines.tax_ids.filtered("is_withholding_tax")
        # A tax marked as withholding after the bill was created still has its tax line.
        res["tax_line_ids"] = [vals for vals in res["tax_line_ids"] if vals[2]["tax_id"] not in withholding_taxes.ids]
        for tax in withholding_taxes:
            res["tax_line_ids"].append(
                Command.create(
                    {
                        "tax_id": tax.id,
                        "amount": move._get_withholding_amount(tax),
                        "new_tax": False,
                        "amount_from_withholding": True,
                    }
                )
            )
        return res

    def action_update_tax(self):
        """Link and unlink the withholding taxes, then let the base wizard handle the rest.

        Withholding lines are removed from the wizard before calling super, so no
        manual amount is stored or applied for them.
        """
        move = self.move_id
        withholding_lines = self.tax_line_ids.filtered("tax_id.is_withholding_tax")
        product_lines = move.invoice_line_ids.filtered(lambda l: l.display_type == "product")
        current_taxes = product_lines.tax_ids.filtered("is_withholding_tax")
        wizard_taxes = withholding_lines.tax_id
        commands = [Command.unlink(tax.id) for tax in current_taxes - wizard_taxes]
        commands += [Command.link(tax.id) for tax in wizard_taxes - current_taxes]
        if commands:
            product_lines.write({"tax_ids": commands})
        if move.line_ids.tax_line_id.filtered("is_withholding_tax"):
            # Drop the old tax line, or the base wizard would take the tax as removed.
            container = {"records": move, "self": move}
            with move._check_balanced(container), move._sync_dynamic_lines(container):
                move._recompute_tax_lines_from_base_lines()
        withholding_lines.unlink()
        return super().action_update_tax()


class AccountInvoiceTaxLine(models.TransientModel):
    _inherit = "account.invoice.tax_line"

    is_withholding_tax = fields.Boolean(related="tax_id.is_withholding_tax")

    amount_from_withholding = fields.Boolean()

    @api.onchange("tax_id")
    def _onchange_tax_id_withholding(self):
        # If another tax replaces a withholding, the line starts again as a new one.
        move = self.invoice_tax_id.move_id
        if self.tax_id.is_withholding_tax and move:
            self.amount = move._get_withholding_amount(self.tax_id)
            self.amount_from_withholding = True
        elif self.amount_from_withholding:
            self.amount = 0.0
            self.amount_from_withholding = False
            self.new_tax = True
