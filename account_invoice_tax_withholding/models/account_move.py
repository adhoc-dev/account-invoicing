from odoo import models


class AccountMove(models.Model):
    _inherit = "account.move"

    def _get_withholding_amount(self, tax):
        """Return the amount of the withholding ``tax`` on the bill.

        Same computation as ``_compute_withholding_total_amount``, for one tax. If no
        product line has it yet, it is computed on all of them, as the wizard links it.
        """
        self.ensure_one()
        AccountTax = self.env["account.tax"]
        product_lines = self.invoice_line_ids.filtered(lambda l: l.display_type == "product")
        amount = 0.0
        for line in product_lines.filtered(lambda l: tax in l.tax_ids) or product_lines:
            base_line = AccountTax._prepare_base_line_for_taxes_computation(
                line,
                tax_ids=line.tax_ids | tax,
                price_unit=line.price_unit,
                quantity=line.quantity,
                currency_id=self.currency_id,
                calculate_withholding_taxes=True,
            )
            AccountTax._add_tax_details_in_base_line(base_line, self.company_id)
            AccountTax._round_base_lines_tax_details([base_line], self.company_id)
            for tax_data in base_line["tax_details"]["taxes_data"]:
                if tax_data["tax"] == tax:
                    amount += tax_data["tax_amount_currency"]
        return self.currency_id.round(-amount)
