"""One module per market. Each offers the same three functions, so adding US stocks means adding us.py
(with EDGAR behind it) and one line here:

    quarters(n, today)                  -> quarter labels, newest first
    filings(stock, quarters, refresh)   -> {quarter: {results, presentation, press_release}}, transcript candidates
    backup_transcripts(stock, quarter)  -> more transcript candidates, when the main source has none
"""

from . import india

MARKETS = {"IN": india}


def for_stock(stock):
    market = stock.get("market", "IN")
    if market not in MARKETS:
        raise ValueError(f"{stock['ticker']}: market {market!r} is not supported yet")
    return MARKETS[market]
