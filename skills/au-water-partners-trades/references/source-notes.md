# Source notes

- Primary owner: Water Partners
- Primary source: https://traderoom.waterpartners.org.au/permanenttrade/previoushistory?Adjustment=0
- Data licence: © Water Partners. All rights reserved.
- Declared outbound hosts: traderoom.waterpartners.org.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public Permanent Traderoom links to History of Trades. Adjustment 0
selects this season and 1 selects the previous season. Each response
contains the whole table. The website paginates it locally in blocks of
50. The CLI checks the season heading, headers, footer and both totals.
It reads only the history table and preserves repeated trades.

Dates are Australian calendar days. There is no publication timestamp
or stated update interval. `meta.latest_data` is the latest verified
trade date before filtering. Check the returned dates before quoting.
Prices and ML are decimal strings preserving the displayed precision.
A discrepancy with the footer may reflect rounding. In this case or
when rows cannot be read, `meta.partial` is true. `meta.skipped` identifies
unreadable rows by their one-based position and date where available.
A missing table, stale season, or no verifiable trades is an error. An
empty table with zero season totals is also an error (exit 6), because the
page does not say that the season has no trades.

scripts/provenance.py supplies the JSON envelope. Invalid inputs exit 2,
blocks or rate limits 4, network failures 5 and source errors 6.
scripts/test_contract.py uses trimmed table structure with invented
transactions because the source reserves rights. scripts/smoke_test.py
checks fixtures then reads the previous season.

The site’s robots.txt excludes named crawlers including GPTBot and ClaudeBot and signals reference use only, without AI training.
