# -*- coding: utf-8 -*-
"""1.3.0: keep the books of existing connections exactly as they were.

1.3.0 can book Tally's opening and month-end closing stock value in Odoo
("Book Tally Stock Value"). It is on for new connections. A connection that
was already syncing may have its own stock entries, so the option starts off
there and is switched on by the user (Tally instance > Sync Policy).
"""
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    cr.execute("UPDATE tally_instance SET post_stock_valuation = FALSE")
    _logger.info("tally_integration 1.3.0: 'Book Tally Stock Value' left off on %s existing "
                 "connection(s)", cr.rowcount)
