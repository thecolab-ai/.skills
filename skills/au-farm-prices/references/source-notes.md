# ABARES weekly indicators

- Authentication: none
- Last verified: 2026-12-23
- Source: https://www.agriculture.gov.au/abares/data/weekly-commodity-price-update

One request reads the complete HTML table under Current indicators.
There are no further pages. Before filtering, require all four groups,
at least 8 world, 5 grain, 5 livestock and 4 dairy indicators and all
eight labelled columns. JSON metadata counts all indicators and rows
returned. Retrieval time is UTC.

ABARES updates on Thursdays. Global Dairy Trade follows the first and
third Tuesdays of each month. The skill rejects future issues and issues
older than ten calendar days. Week average dates retain their displayed
day and month. For freshness only, use the issue year, taking December
as the preceding year in January issues. Flag rows over ten days old
(24 days for dairy) using Canberra local dates via Australia/Sydney,
including daylight saving. These thresholds are local checks.

Run `python3 scripts/test_contract.py` offline and `python3 scripts/smoke_test.py`
for one live lookup. The fixture retains trimmed department table structure
and headings with synthetic labels and prices. The CLI uses
`scripts/provenance.py` for JSON results and errors. Exit codes cover input
(2), missing timezone data (3), blocked access (4), network failure (5)
and unexpected or stale tables (6).
