# -*- coding: utf-8 -*-
"""1.3.1: remember which stock came from Tally.

From 1.3.1 Tally's quantity no longer replaces stock that was changed in Odoo.
Products imported from Tally before the upgrade start from their current
quantity, so a company that keeps its stock in Tally continues to follow it.
Products with receipts or deliveries in Odoo are recognised by those moves.
"""
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    cr.execute("""
        UPDATE tally_mapping m
           SET tally_stock_recorded = TRUE,
               tally_stock_qty = COALESCE((
                   SELECT SUM(q.quantity)
                     FROM stock_quant q
                     JOIN stock_location l ON l.id = q.location_id
                    WHERE q.product_id = m.odoo_res_id
                      AND l.usage = 'internal'
                      AND q.company_id = i.company_id), 0)
          FROM tally_instance i
         WHERE i.id = m.instance_id
           AND m.entity = 'stock_item'
           AND m.odoo_model_name = 'product.product'
           AND m.last_origin = 'tally'
    """)
    _logger.info("tally_integration 1.3.1: starting stock recorded for %s Tally product(s)", cr.rowcount)
